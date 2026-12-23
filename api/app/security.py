import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict, deque

from itsdangerous import BadData, URLSafeTimedSerializer

from . import config

TOKEN_MAX_AGE = 12 * 3600


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(candidate.hex(), digest)


def _serializer() -> URLSafeTimedSerializer:
    if not config.SECRET_KEY:
        raise RuntimeError("SECRET_KEY não definida")
    return URLSafeTimedSerializer(config.SECRET_KEY, salt="store-session")


def make_token(store_id: int) -> str:
    return _serializer().dumps(store_id)


def read_token(token: str) -> int | None:
    try:
        return _serializer().loads(token, max_age=TOKEN_MAX_AGE)
    except BadData:
        return None


def new_public_key() -> str:
    return "pk_" + secrets.token_urlsafe(24)


class RateLimiter:
    """Janela deslizante em memória (suficiente para uma instância da API)."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self.hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        queue = self.hits[key]
        while queue and now - queue[0] > self.seconds:
            queue.popleft()
        if len(queue) >= self.limit:
            return False
        queue.append(now)
        return True
