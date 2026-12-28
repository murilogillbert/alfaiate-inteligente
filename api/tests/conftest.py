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
    from sqlalchemy import delete

    from app import routes_public
    from app.db import Session, init_db
    from app.models import Hit

    routes_public.job_limit.hits.clear()
    init_db()
    with Session() as session:
        session.execute(delete(Hit))
        session.commit()
