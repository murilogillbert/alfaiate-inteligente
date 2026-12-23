import os
from pathlib import Path

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./virfi.db")
SECRET_KEY = os.getenv("SECRET_KEY", "")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:8088").rstrip("/")
SIGNUP_CREDITS = int(os.getenv("SIGNUP_CREDITS", "0"))
TRYON_ENABLED = os.getenv("TRYON_ENABLED", "0") == "1"
DATA_DIR = Path(os.getenv("DATA_DIR", "./data"))
UPLOADS = DATA_DIR / "uploads"
PRODUCTS = DATA_DIR / "products"
RESULTS = DATA_DIR / "results"

MAX_UPLOAD_BYTES = 12 * 1024 * 1024
# LGPD: prazos de retenção. Fotos do cliente são apagadas logo após o processamento.
JOB_TTL_SECONDS = 24 * 3600
JOB_TIMEOUT_SECONDS = 15 * 60
CONSENT_VERSION = "2026-12"
