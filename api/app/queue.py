"""Fila simples sobre o banco: um pedido por vez em cada worker."""
import logging
import time
from datetime import timedelta

from sqlalchemy import select

from . import config, credits
from .db import Session, init_db
from .models import Job, now
from .routes_public import delete_uploads

log = logging.getLogger("fila")


class UserError(ValueError):
    """Falha que pode ser mostrada ao cliente final."""


def claim(session, kind: str) -> Job | None:
    job = session.scalar(
        select(Job)
        .where(Job.status == "queued", Job.kind == kind)
        .order_by(Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job:
        job.status, job.started_at = "running", now()
        session.commit()
    return job


def finish(job_id: str, result: dict | None, error: str | None) -> None:
    with Session() as session:
        job = session.get(Job, job_id)
        if not job or job.status != "running":
            return
        job.status = "failed" if error else "done"
        job.result, job.error = result, error
        if error:  # falhou: o crédito volta para a loja
            credits.add(session, job.store_id, 1, "estorno", job.id)
        session.commit()


def process_one(kind: str, handler, user_errors: tuple = (UserError,)) -> bool:
    with Session() as session:
        job = claim(session, kind)
    if not job:
        return False
    result, error = None, None
    try:
        result = handler(job.inputs)
    except user_errors as exc:
        error = str(exc)
    except Exception:
        log.exception("falha no pedido %s", job.id)
        error = "Erro no processamento. Tente novamente."
    finally:
        delete_uploads(job.inputs.get("photos", {}))  # LGPD: foto não fica guardada
    finish(job.id, result, error)
    return True


def purge() -> None:
    """Apaga pedidos vencidos e devolve o crédito dos que travaram."""
    with Session() as session:
        stuck = session.scalars(
            select(Job).where(
                Job.status == "running", Job.started_at < now() - timedelta(seconds=config.JOB_TIMEOUT_SECONDS)
            )
        ).all()
        for job in stuck:
            job.status, job.error = "failed", "Processamento interrompido."
            credits.add(session, job.store_id, 1, "estorno", job.id)
            delete_uploads(job.inputs.get("photos", {}))
        old = session.scalars(
            select(Job).where(Job.created_at < now() - timedelta(seconds=config.JOB_TTL_SECONDS))
        ).all()
        for job in old:
            if job.status in ("queued", "running"):
                if job.status == "queued":
                    credits.add(session, job.store_id, 1, "estorno", job.id)
            delete_uploads(job.inputs.get("photos", {}))
            if job.result and job.result.get("image"):
                (config.RESULTS / job.result["image"]).unlink(missing_ok=True)
            session.delete(job)
        session.commit()


def run(kind: str, handler, user_errors: tuple = (UserError,)) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    init_db()
    log.info("worker '%s' pronto", kind)
    last_purge = 0.0
    while True:
        if time.monotonic() - last_purge > 300:
            purge()
            last_purge = time.monotonic()
        if not process_one(kind, handler, user_errors):
            time.sleep(0.5)
