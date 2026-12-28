import os
from pathlib import Path

# Na Vercel só roda a gestão, e o único lugar gravável é /tmp
SERVERLESS = bool(os.getenv("VERCEL"))
# "tudo" (uma máquina só), "gestao" (cadastro, pagamento, snippet) ou "processamento" (fotos e medidas)
ROLE = os.getenv("ROLE") or ("gestao" if SERVERLESS else "tudo")
if ROLE not in ("tudo", "gestao", "processamento"):
    raise RuntimeError(f"ROLE inválido: {ROLE}")
# Endereço público do processamento, quando ele fica em outra máquina
PROCESSING_URL = os.getenv("PROCESSING_URL", "").strip().rstrip("/")
# Cabeçalho em que o proxy da frente informa o IP do cliente (ex.: cf-connecting-ip)
CLIENT_IP_HEADER = os.getenv("CLIENT_IP_HEADER") or ("x-real-ip" if SERVERLESS else "")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./virfi.db")
# O painel do Supabase entrega "postgresql://"; o driver usado aqui é o psycopg 3
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.removeprefix(_prefix)
# Fotos das peças no Supabase Storage (bucket privado). Vazio: disco local
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET") or "produtos"
SECRET_KEY = os.getenv("SECRET_KEY", "")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:8088").rstrip("/")
SIGNUP_CREDITS = int(os.getenv("SIGNUP_CREDITS", "0"))
TRYON_ENABLED = os.getenv("TRYON_ENABLED", "0") == "1"
DATA_DIR = Path(os.getenv("DATA_DIR") or ("/tmp/virfi" if SERVERLESS else "./data"))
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
