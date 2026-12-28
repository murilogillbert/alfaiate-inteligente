import json
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config, routes_billing, routes_public, routes_store
from .db import init_db

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    # O processamento não abre sessões de painel: não precisa da chave
    if config.ROLE != "processamento" and len(config.SECRET_KEY) < 16:
        raise RuntimeError("Defina SECRET_KEY (scripts/gerar-env.ps1)")
    init_db()
    yield


app = FastAPI(title="Virfi - Alfaiate Inteligente", lifespan=lifespan)
# O CORS só libera o navegador; quem autoriza cada loja é a checagem de Origin
# junto com a chave pública (routes_public.widget_store). Não há cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["X-Store-Key", "Content-Type"],
)
MANAGEMENT = config.ROLE in ("tudo", "gestao")
if MANAGEMENT:
    app.include_router(routes_store.router)
    app.include_router(routes_billing.router)
if config.ROLE in ("tudo", "processamento"):
    app.include_router(routes_public.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


if MANAGEMENT:
    pages = APIRouter()

    @pages.get("/widget.js")
    def widget():
        """O snippet é servido pela gestão e envia as fotos direto ao processamento."""
        code = (STATIC / "widget.js").read_text(encoding="utf-8")
        code = code.replace('"__PROCESSAMENTO__"', json.dumps(config.PROCESSING_URL))
        return Response(code, media_type="application/javascript")

    @pages.get("/")
    def dashboard():
        return FileResponse(STATIC / "painel.html")

    @pages.get("/demo")
    def demo():
        return FileResponse(STATIC / "demo.html")

    @pages.get("/admin")
    def admin_page():
        return FileResponse(STATIC / "admin.html")

    @pages.get("/privacidade")
    def privacy():
        page = (STATIC / "privacidade.html").read_text(encoding="utf-8")
        page = page.replace("{{controlador}}", escape(config.PRIVACY_CONTROLLER))
        return HTMLResponse(page.replace("{{contato}}", escape(config.PRIVACY_CONTACT)))

    app.include_router(pages)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
