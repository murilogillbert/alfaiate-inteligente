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
)
