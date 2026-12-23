import hmac

from fastapi import Header, HTTPException, Request

from . import config, security
from .db import Session
from .models import Store


def db():
    with Session() as session:
        yield session


def current_store(authorization: str = Header(default="")) -> Store:
    store_id = security.read_token(authorization.removeprefix("Bearer ").strip())
    if store_id is not None:
        with Session() as session:
            store = session.get(Store, store_id)
            if store:
                return store
    raise HTTPException(401, "Sessão inválida ou expirada.")


def admin(x_admin_token: str = Header(default="")) -> None:
    if not config.ADMIN_TOKEN or not hmac.compare_digest(x_admin_token.encode(), config.ADMIN_TOKEN.encode()):
        raise HTTPException(401, "Token de administrador inválido.")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"
