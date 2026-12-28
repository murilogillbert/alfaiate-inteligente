"""Compra de créditos: loja, administrador e aviso do Mercado Pago."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select

from . import config, payments, security
from .deps import admin, client_ip, current_store, db
from .models import Order, Store, new_id
from .schemas import NewOrder

router = APIRouter(prefix="/api")
webhook_limit = security.SharedRateLimiter("webhook", limit=120, seconds=60)
MAX_PENDING = 5


def _out(o: Order) -> dict:
    return {
        "id": o.id,
        "credits": o.credits,
        "price": o.price_cents / 100,
        "status": o.status,
        "checkout_url": o.checkout_url if o.status == "pending" else None,
        "created_at": o.created_at.isoformat(),
    }


def _own_order(session, store: Store, order_id: str) -> Order:
    order = session.get(Order, order_id)
    if not order or order.store_id != store.id:
        raise HTTPException(404, "Compra não encontrada.")
    return order


@router.get("/billing")
def billing(store: Store = Depends(current_store), session=Depends(db)):
    orders = session.scalars(
        select(Order).where(Order.store_id == store.id).order_by(Order.created_at.desc()).limit(10)
    )
    return {
        "online": bool(config.MP_ACCESS_TOKEN),
        "instructions": config.PAYMENT_INSTRUCTIONS,
        "packs": [{"credits": c, "price": p / 100} for c, p in payments.packs().items()],
        "orders": [_out(o) for o in orders],
    }


@router.post("/orders", status_code=201)
def create_order(data: NewOrder, store: Store = Depends(current_store), session=Depends(db)):
    price = payments.packs().get(data.credits)
    if price is None:
        raise HTTPException(400, "Pacote inexistente.")
    pending = session.scalar(
        select(func.count()).select_from(Order).where(Order.store_id == store.id, Order.status == "pending")
    )
    if pending >= MAX_PENDING:
        raise HTTPException(409, "Há compras demais aguardando pagamento. Cancele alguma antes.")
    order = Order(id=new_id(), store_id=store.id, credits=data.credits, price_cents=price)
    if config.MP_ACCESS_TOKEN:
        try:
            order.provider_id, order.checkout_url = payments.create_checkout(order, store.email)
        except payments.PaymentError as exc:
            raise HTTPException(502, str(exc)) from None
    session.add(order)
    session.commit()
    return _out(order)


@router.post("/orders/{order_id}/check")
def check_order(order_id: str, store: Store = Depends(current_store), session=Depends(db)):
    """Para quando o aviso automático não chega (ex.: rodando em localhost)."""
    order = _own_order(session, store, order_id)
    if order.provider_id:
        try:
            payments.sync(session, order)
        except payments.PaymentError as exc:
            raise HTTPException(502, str(exc)) from None
        session.refresh(order)
    return _out(order)


@router.delete("/orders/{order_id}", status_code=204)
def cancel_order(order_id: str, store: Store = Depends(current_store), session=Depends(db)):
    order = _own_order(session, store, order_id)
    if order.status != "pending":
        raise HTTPException(409, "Só compras pendentes podem ser canceladas.")
    if order.provider_id:  # o link de pagamento continua válido: mantém o registro
        order.status = "cancelled"
    else:
        session.delete(order)
    session.commit()


@router.post("/payments/mercadopago")
async def mercadopago_webhook(request: Request, session=Depends(db)):
    if not webhook_limit.allow(client_ip(request)):
        raise HTTPException(429, "Muitos avisos.")
    provider_id = request.query_params.get("data.id")
    if not provider_id:
        try:
            provider_id = (await request.json())["data"]["id"]
        except Exception:
            return {"ok": True}
    order = session.scalar(select(Order).where(Order.provider_id == str(provider_id)))
    if order:  # id desconhecido é ignorado sem consultar ninguém
        if order.status == "cancelled":  # cancelado aqui, mas pago pelo link antigo
            order.status = "pending"
            session.commit()
        try:
            payments.sync(session, order)
        except payments.PaymentError as exc:
            raise HTTPException(502, str(exc)) from None  # o Mercado Pago tenta de novo
    return {"ok": True}


@router.get("/admin/orders", dependencies=[Depends(admin)])
def admin_orders(session=Depends(db)):
    rows = session.execute(
        select(Order, Store.name, Store.email)
        .join(Store, Store.id == Order.store_id)
        .order_by(Order.created_at.desc())
        .limit(100)
    )
    return [{**_out(o), "store": name, "email": email} for o, name, email in rows]


@router.post("/admin/orders/{order_id}/confirm", dependencies=[Depends(admin)])
def admin_confirm(order_id: str, session=Depends(db)):
    order = session.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Compra não encontrada.")
    if not payments.mark_paid(session, order):
        raise HTTPException(409, "Essa compra não está pendente.")
    session.commit()
    return {"status": "paid"}
