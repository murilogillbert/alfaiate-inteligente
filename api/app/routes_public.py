"""Endpoints chamados pelo widget na loja do cliente."""
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from . import config, credits, security
from .deps import client_ip, db
from .models import Job, Product, Store, new_id
from .sizing import recommend
from .uploads import save_image

router = APIRouter(prefix="/api/public")
ClothingFit = Literal["justa", "normal", "larga"]
job_limit = security.RateLimiter(limit=8, seconds=60)


def widget_store(
    x_store_key: str = Header(default=""),
    origin: str = Header(default=""),
    session=Depends(db),
) -> Store:
    store = session.scalar(select(Store).where(Store.public_key == x_store_key))
    if not store:
        raise HTTPException(401, "Chave da loja inválida.")
    # Requisições da própria página do sistema (demonstração) são sempre aceitas
    if origin and origin.lower() not in [*store.allowed_origins, config.PUBLIC_URL.lower()]:
        raise HTTPException(403, "Este site não está autorizado no painel da loja.")
    return store


@router.get("/config")
def widget_config(product_id: str = "", store: Store = Depends(widget_store), session=Depends(db)):
    product = None
    if product_id:
        product = session.scalar(
            select(Product).where(Product.store_id == store.id, Product.external_id == product_id)
        )
    return {
        "store": store.name,
        "available": store.credits > 0,
        "tryon": bool(config.TRYON_ENABLED and product and product.image),
        "product": {"name": product.name, "sex": product.sex} if product else None,
    }


def _enqueue(session, store: Store, kind: str, job_id: str, inputs: dict) -> str:
    if not credits.debit(session, store.id, job_id):
        raise HTTPException(402, "A loja está sem créditos de processamento.")
    session.add(
        Job(id=job_id, store_id=store.id, kind=kind, inputs=inputs, consent_version=config.CONSENT_VERSION)
    )
    session.commit()
    return job_id


def _check(request: Request, consent: bool):
    if not consent:
        raise HTTPException(400, "É preciso autorizar o uso das fotos.")
    if not job_limit.allow(client_ip(request)):
        raise HTTPException(429, "Muitos envios seguidos. Aguarde um minuto.")


def _save_uploads(job_id: str, files: dict) -> dict:
    saved = {}
    try:
        for view, upload in files.items():
            if upload is not None and upload.filename:
                saved[view] = f"{job_id}-{view}.jpg"
                save_image(upload, config.UPLOADS / saved[view])
    except Exception:
        delete_uploads(saved)
        raise
    return saved


def delete_uploads(names: dict) -> None:
    for name in names.values():
        (config.UPLOADS / name).unlink(missing_ok=True)


@router.post("/measurements", status_code=202)
def create_measurement(
    request: Request,
    front: UploadFile = File(...),
    side: UploadFile | None = File(None),
    height_cm: float = Form(..., ge=120, le=220),
    sex: Literal["female", "male"] = Form(...),
    weight_kg: float | None = Form(None, ge=30, le=250),
    top_fit: ClothingFit = Form("justa"),
    bottom_fit: ClothingFit = Form("justa"),
    product_id: str = Form("", max_length=120),
    consent: bool = Form(False),
    store: Store = Depends(widget_store),
    session=Depends(db),
):
    _check(request, consent)
    job_id = new_id()
    photos = _save_uploads(job_id, {"front": front, "side": side})
    inputs = {
        "photos": photos,
        "height_cm": height_cm,
        "sex": sex,
        "weight_kg": weight_kg,
        "top_fit": top_fit,
        "bottom_fit": bottom_fit,
        "product_id": product_id,
    }
    try:
        return {"job_id": _enqueue(session, store, "measure", job_id, inputs)}
    except Exception:
        delete_uploads(photos)
        raise


@router.post("/tryon", status_code=202)
def create_tryon(
    request: Request,
    front: UploadFile = File(...),
    product_id: str = Form(..., max_length=120),
    consent: bool = Form(False),
    store: Store = Depends(widget_store),
    session=Depends(db),
):
    if not config.TRYON_ENABLED:
        raise HTTPException(404, "Prova virtual não está ativa.")
    _check(request, consent)
    product = session.scalar(select(Product).where(Product.store_id == store.id, Product.external_id == product_id))
    if not product or not product.image:
        raise HTTPException(404, "Produto sem foto para prova virtual.")
    job_id = new_id()
    photos = _save_uploads(job_id, {"front": front})
    inputs = {"photos": photos, "garment": product.image, "category": product.category}
    try:
        return {"job_id": _enqueue(session, store, "tryon", job_id, inputs)}
    except Exception:
        delete_uploads(photos)
        raise


def _job(session, store: Store, job_id: str) -> Job:
    job = session.get(Job, job_id)
    if not job or job.store_id != store.id:
        raise HTTPException(404, "Pedido não encontrado ou expirado.")
    return job


@router.get("/jobs/{job_id}")
def get_job(job_id: str, store: Store = Depends(widget_store), session=Depends(db)):
    job = _job(session, store, job_id)
    body = {"status": job.status, "kind": job.kind, "error": job.error}
    if job.status != "done" or job.kind != "measure":
        return body
    result = job.result
    body["result"] = result
    values = {k: m["value"] for k, m in result["measurements"].items()}
    wanted = job.inputs.get("product_id")
    query = select(Product).where(Product.store_id == store.id)
    if wanted:
        query = query.where(Product.external_id == wanted)
    else:
        query = query.where(Product.sex.in_(["unisex", job.inputs["sex"]]))
    recommendations = []
    for product in session.scalars(query):
        sizes = recommend(values, product.category, product.fit, product.sizes)
        if sizes or wanted:
            recommendations.append({"product_id": product.external_id, "name": product.name, "sizes": sizes})
    recommendations.sort(key=lambda r: -(r["sizes"][0]["compatibility"] if r["sizes"] else 0))
    body["recommendations"] = recommendations[:10]
    return body


@router.get("/jobs/{job_id}/image")
def job_image(job_id: str, store: Store = Depends(widget_store), session=Depends(db)):
    job = _job(session, store, job_id)
    if job.kind != "tryon" or job.status != "done":
        raise HTTPException(404, "Imagem indisponível.")
    return FileResponse(config.RESULTS / job.result["image"], media_type="image/jpeg")


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, store: Store = Depends(widget_store), session=Depends(db)):
    """Direito de exclusão: o cliente apaga suas medidas na hora."""
    job = _job(session, store, job_id)
    if job.status == "running":
        raise HTTPException(409, "Aguarde o processamento terminar.")
    if job.status == "queued":
        credits.add(session, store.id, 1, "cancelado pelo cliente", job.id)
    delete_uploads(job.inputs.get("photos", {}))
    if job.result and job.result.get("image"):
        (config.RESULTS / job.result["image"]).unlink(missing_ok=True)
    session.delete(job)
    session.commit()
