from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import config, routes_billing, routes_public, routes_store
from .db import init_db

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    if len(config.SECRET_KEY) < 16:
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
app.include_router(routes_store.router)
app.include_router(routes_public.router)
app.include_router(routes_billing.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/widget.js")
def widget():
    return FileResponse(STATIC / "widget.js", media_type="application/javascript")


@app.get("/")
def dashboard():
    return FileResponse(STATIC / "painel.html")


@app.get("/demo")
def demo():
    return FileResponse(STATIC / "demo.html")


@app.get("/admin")
def admin_page():
    return FileResponse(STATIC / "admin.html")


@app.get("/privacidade")
def privacy():
    page = (STATIC / "privacidade.html").read_text(encoding="utf-8")
    page = page.replace("{{controlador}}", escape(config.PRIVACY_CONTROLLER))
    return HTMLResponse(page.replace("{{contato}}", escape(config.PRIVACY_CONTACT)))


app.mount("/static", StaticFiles(directory=STATIC), name="static")
