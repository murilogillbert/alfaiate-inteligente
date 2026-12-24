import os
import tempfile

# Precisa valer antes de qualquer import do app
_dir = tempfile.mkdtemp()
os.environ.update(
    DATABASE_URL=f"sqlite:///{_dir}/test.db",
    DATA_DIR=_dir,
    SECRET_KEY="x" * 32,
    ADMIN_TOKEN="admin-test",
    SIGNUP_CREDITS="0",
    TRYON_ENABLED="0",
    PUBLIC_URL="http://testserver",
    CREDIT_PACKS="1000:220",
    MP_ACCESS_TOKEN="",
    SMTP_HOST="",
)

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def sem_limite_entre_testes():
    from app import routes_billing, routes_public, routes_store

    for limiter in (routes_store.auth_limit, routes_public.job_limit, routes_billing.webhook_limit):
        limiter.hits.clear()
