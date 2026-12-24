"""Pacotes de créditos e integração com o Mercado Pago (Checkout Pro, API de Orders)."""
import logging
from decimal import Decimal

import httpx
from sqlalchemy import update

from . import config, credits
from .models import Order, now

API = "https://api.mercadopago.com/v1/orders"
log = logging.getLogger("pagamentos")


class PaymentError(RuntimeError):
    pass


def packs() -> dict[int, int]:
    """{créditos: preço em centavos}"""
    out = {}
    for item in config.CREDIT_PACKS.split(","):
        amount, price = item.strip().split(":")
        out[int(amount)] = int(Decimal(price) * 100)
    return out


def _call(method: str, url: str, **kwargs) -> dict:
    headers = {"Authorization": f"Bearer {config.MP_ACCESS_TOKEN}", **kwargs.pop("headers", {})}
    try:
        response = httpx.request(method, url, headers=headers, timeout=20, **kwargs)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Mercado Pago: %s", exc)
        raise PaymentError("O Mercado Pago não respondeu. Tente novamente em instantes.") from exc


def create_checkout(order: Order, email: str) -> tuple[str, str]:
    """Cria a cobrança e devolve (id no Mercado Pago, endereço de pagamento)."""
    price = f"{order.price_cents / 100:.2f}"
    online = {"success_url": config.PUBLIC_URL, "failure_url": config.PUBLIC_URL, "pending_url": config.PUBLIC_URL}
    if config.PUBLIC_URL.startswith("https://"):
        online["auto_return"] = "approved"
    body = {
        "type": "online",
        "processing_mode": "manual",
        "total_amount": price,
        "external_reference": order.id,
        "payer": {"email": email},
        "items": [{"title": f"{order.credits} créditos Virfi", "quantity": 1, "unit_price": price}],
        "config": {"online": online},
    }
    data = _call("POST", API, json=body, headers={"X-Idempotency-Key": order.id})
    return data["id"], data["checkout_url"]


def _move(session, order: Order, old: str, new: str, **values) -> bool:
    """Troca o estado só uma vez, mesmo com avisos repetidos ou simultâneos."""
    done = session.execute(update(Order).where(Order.id == order.id, Order.status == old).values(status=new, **values))
    return done.rowcount == 1


def mark_paid(session, order: Order) -> bool:
    if not _move(session, order, "pending", "paid", paid_at=now()):
        return False
    credits.add(session, order.store_id, order.credits, "compra de pacote")
    return True


def sync(session, order: Order) -> None:
    """Consulta o Mercado Pago: o aviso recebido nunca é aceito sem conferência."""
    data = _call("GET", f"{API}/{order.provider_id}")
    if data.get("external_reference") != order.id:
        log.warning("pedido %s: referência não confere", order.id)
        return
    status = data.get("status")
    if status == "processed" and data.get("status_detail") == "accredited":
        paid = int(Decimal(str(data.get("total_paid_amount") or "0")) * 100)
        if paid >= order.price_cents:
            mark_paid(session, order)
        else:
            log.warning("pedido %s: valor pago menor que o preço", order.id)
    elif status in ("refunded", "charged_back"):
        if _move(session, order, "paid", "refunded"):
            credits.add(session, order.store_id, -order.credits, "pagamento devolvido")
        else:
            _move(session, order, "pending", "cancelled")
    elif status in ("canceled", "expired"):
        _move(session, order, "pending", "cancelled")
    session.commit()
