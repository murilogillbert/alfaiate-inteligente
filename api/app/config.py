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

# Venda de créditos: "quantidade:preço em reais", separados por vírgula
CREDIT_PACKS = os.getenv("CREDIT_PACKS") or "1000:220"
# Token do Mercado Pago. Sem ele, o pedido fica pendente até o administrador confirmar.
MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN", "")
PAYMENT_INSTRUCTIONS = os.getenv("PAYMENT_INSTRUCTIONS", "")

# E-mail para recuperação de senha. Sem SMTP, o administrador gera o link.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT") or "587")
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM") or SMTP_USER

# Identificação no aviso de privacidade
PRIVACY_CONTROLLER = os.getenv("PRIVACY_CONTROLLER") or "[preencher: razão social e CNPJ]"
PRIVACY_CONTACT = os.getenv("PRIVACY_CONTACT") or "[preencher: e-mail do encarregado]"
