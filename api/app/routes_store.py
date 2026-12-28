"""Painel do lojista e administração."""
from datetime import timedelta
from io import BytesIO

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import config, credits, mail, security, storage
from .deps import admin, client_ip, current_store, db
from .models import CreditEntry, Product, Store, new_id, now
from .schemas import ChangePassword, Credits, Forgot, Login, ProductIn, Register, Reset, Settings
from .uploads import save_image

router = APIRouter(prefix="/api")
auth_limit = security.SharedRateLimiter("auth", limit=10, seconds=60)


def _limit(request: Request):
    if not auth_limit.allow(client_ip(request)):
        raise HTTPException(429, "Muitas tentativas. Aguarde um minuto.")


@router.post("/auth/register", status_code=201, dependencies=[Depends(_limit)])
def register(data: Register, session=Depends(db)):
    store = Store(
        name=data.name,
        email=data.email.lower(),
        password_hash=security.hash_password(data.password),
        public_key=security.new_public_key(),
        allowed_origins=[],
        credits=0,
    )
    session.add(store)
    try:
        session.flush()
    except IntegrityError:
        raise HTTPException(409, "Este e-mail já está cadastrado.") from None
    if config.SIGNUP_CREDITS:
        credits.add(session, store.id, config.SIGNUP_CREDITS, "créditos de teste")
    session.commit()
    return {"token": security.make_token(store)}


@router.post("/auth/login", dependencies=[Depends(_limit)])
def login(data: Login, session=Depends(db)):
    store = session.scalar(select(Store).where(Store.email == data.email.lower()))
    if not store or not security.verify_password(data.password, store.password_hash):
        raise HTTPException(401, "E-mail ou senha incorretos.")
    return {"token": security.make_token(store)}


RESET_MAX_AGE = 3600


def _reset_link(store: Store) -> str:
    # O token vai depois do "#": não aparece em logs de servidor nem de proxy
    return f"{config.PUBLIC_URL}/#reset={security.make_token(store, 'reset')}"


@router.post("/auth/forgot", status_code=202, dependencies=[Depends(_limit)])
def forgot(data: Forgot, tasks: BackgroundTasks, session=Depends(db)):
    """A resposta é sempre igual, para não revelar quais e-mails têm conta."""
    store = session.scalar(select(Store).where(Store.email == data.email.lower()))
    if store and config.SMTP_HOST:
        text = f"Para criar uma nova senha, abra em até 1 hora:\n\n{_reset_link(store)}\n\nSe não foi você, ignore."
        tasks.add_task(mail.send, store.email, "Virfi: nova senha", text)
    return {"email": bool(config.SMTP_HOST)}


@router.post("/auth/reset", dependencies=[Depends(_limit)])
def reset(data: Reset, session=Depends(db)):
    store = security.read_token(data.token, session, Store, "reset", RESET_MAX_AGE)
    if not store:
        raise HTTPException(400, "Link inválido, vencido ou já usado.")
    store.password_hash = security.hash_password(data.password)
    session.commit()
    return {"token": security.make_token(store)}


@router.post("/admin/stores/{store_id}/reset-link", dependencies=[Depends(admin)])
def admin_reset_link(store_id: int, session=Depends(db)):
    store = session.get(Store, store_id)
    if not store:
        raise HTTPException(404, "Loja não encontrada.")
    return {"link": _reset_link(store)}


@router.post("/store/password", dependencies=[Depends(_limit)])
def change_password(data: ChangePassword, store: Store = Depends(current_store), session=Depends(db)):
    """Trocar a senha encerra as outras sessões; devolve o token da sessão atual."""
    store = session.get(Store, store.id)
    if not security.verify_password(data.current, store.password_hash):
        raise HTTPException(400, "Senha atual incorreta.")
    store.password_hash = security.hash_password(data.new)
    session.commit()
    return {"token": security.make_token(store)}


USAGE_DAYS = 30
BRASILIA = timedelta(hours=-3)


def _usage(session, store_id: int) -> dict:
    """Imagens cobradas por dia: débitos menos estornos, ligados a um pedido."""
    today = (now() + BRASILIA).date()
    counts = {today - timedelta(days=n): 0 for n in range(USAGE_DAYS - 1, -1, -1)}
    rows = session.execute(
        select(CreditEntry.delta, CreditEntry.created_at).where(
            CreditEntry.store_id == store_id,
            CreditEntry.job_id.is_not(None),
            CreditEntry.created_at >= now() - timedelta(days=USAGE_DAYS + 1),
        )
    )
    for delta, at in rows:
        day = (at + BRASILIA).date()
        if day in counts:
            counts[day] -= delta
    return {"days": [{"date": d.isoformat(), "count": max(0, n)} for d, n in counts.items()]}


@router.get("/store")
def profile(store: Store = Depends(current_store), session=Depends(db)):
    entries = session.scalars(
        select(CreditEntry).where(CreditEntry.store_id == store.id).order_by(CreditEntry.id.desc()).limit(30)
    )
    snippet = f'<script src="{config.PUBLIC_URL}/widget.js" data-store-key="{store.public_key}" defer></script>'
    return {
        "id": store.id,
        "name": store.name,
        "email": store.email,
        "credits": store.credits,
        "public_key": store.public_key,
        "allowed_origins": store.allowed_origins,
        "snippet": snippet,
        "usage": _usage(session, store.id),
        "history": [{"delta": e.delta, "reason": e.reason, "at": e.created_at.isoformat()} for e in entries],
    }


@router.put("/store")
def update_settings(data: Settings, store: Store = Depends(current_store), session=Depends(db)):
    session.get(Store, store.id).allowed_origins = data.allowed_origins
    session.commit()
    return {"allowed_origins": data.allowed_origins}


def _product_out(p: Product) -> dict:
    return {
        "id": p.id,
        "external_id": p.external_id,
        "name": p.name,
        "category": p.category,
        "fit": p.fit,
        "sex": p.sex,
        "sizes": p.sizes,
        "has_image": bool(p.image),
    }


def _own_product(session, store: Store, product_id: int) -> Product:
    product = session.get(Product, product_id)
    if not product or product.store_id != store.id:
        raise HTTPException(404, "Produto não encontrado.")
    return product


@router.get("/products")
def list_products(store: Store = Depends(current_store), session=Depends(db)):
    rows = session.scalars(select(Product).where(Product.store_id == store.id).order_by(Product.name))
    return [_product_out(p) for p in rows]


def _save_product(session, product: Product, data: ProductIn):
    for key, value in data.model_dump(mode="json", exclude_none=True).items():
        setattr(product, key, value)
    session.add(product)
    try:
        session.commit()
    except IntegrityError:
        raise HTTPException(409, "Já existe um produto com este código.") from None
    return _product_out(product)


@router.post("/products", status_code=201)
def create_product(data: ProductIn, store: Store = Depends(current_store), session=Depends(db)):
    return _save_product(session, Product(store_id=store.id), data)


@router.put("/products/{product_id}")
def update_product(product_id: int, data: ProductIn, store: Store = Depends(current_store), session=Depends(db)):
    return _save_product(session, _own_product(session, store, product_id), data)


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, store: Store = Depends(current_store), session=Depends(db)):
    product = _own_product(session, store, product_id)
    image = product.image
    session.delete(product)
    session.commit()
    if image:
        storage.delete(image)


@router.put("/products/{product_id}/image")
def product_image(
    product_id: int,
    image: UploadFile = File(...),
    store: Store = Depends(current_store),
    session=Depends(db),
):
    """Foto da peça estendida (flat-lay), usada pela prova virtual."""
    product = _own_product(session, store, product_id)
    name = f"{new_id()}.jpg"
    data = BytesIO()
    save_image(image, data)
    storage.save(name, data.getvalue())
    previous, product.image = product.image, name
    session.commit()
    if previous:
        storage.delete(previous)
    return _product_out(product)


@router.get("/products/{product_id}/image")
def get_product_image(product_id: int, store: Store = Depends(current_store), session=Depends(db)):
    product = _own_product(session, store, product_id)
    if not product.image:
        raise HTTPException(404, "Produto sem imagem.")
    return FileResponse(storage.path(product.image), media_type="image/jpeg")


@router.get("/admin/stores", dependencies=[Depends(admin)])
def admin_stores(session=Depends(db)):
    rows = session.scalars(select(Store).order_by(Store.id))
    return [{"id": s.id, "name": s.name, "email": s.email, "credits": s.credits} for s in rows]


@router.post("/admin/stores/{store_id}/credits", dependencies=[Depends(admin)])
def admin_credits(store_id: int, data: Credits, session=Depends(db)):
    store = session.get(Store, store_id)
    if not store:
        raise HTTPException(404, "Loja não encontrada.")
    credits.add(session, store_id, data.amount, data.reason)
    session.commit()
    session.refresh(store)
    return {"credits": store.credits}
