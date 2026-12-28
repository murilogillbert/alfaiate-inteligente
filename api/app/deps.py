import hmac

from fastapi import Header, HTTPException, Request

from . import config, security
from .db import Session
from .models import Store


def db():
    with Session() as session:
        yield session


def current_store(authorization: str = Header(default="")) -> Store:
    with Session() as session:
        store = security.read_token(authorization.removeprefix("Bearer ").strip(), session, Store)
        if store:
            return store
    raise HTTPException(401, "Sessão inválida ou expirada.")


def admin(x_admin_token: str = Header(default="")) -> None:
    if not config.ADMIN_TOKEN or not hmac.compare_digest(x_admin_token.encode(), config.ADMIN_TOKEN.encode()):
        raise HTTPException(401, "Token de administrador inválido.")


def client_ip(request: Request) -> str:
    if config.CLIENT_IP_HEADER and (value := request.headers.get(config.CLIENT_IP_HEADER)):
        return value.split(",")[0].strip()
    return request.client.host if request.client else "?"
