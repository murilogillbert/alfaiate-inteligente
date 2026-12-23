from sqlalchemy import update

from .models import CreditEntry, Store


def debit(session, store_id: int, job_id: str) -> bool:
    """Reserva um crédito de forma atômica. False se a loja não tiver saldo."""
    done = session.execute(
        update(Store).where(Store.id == store_id, Store.credits > 0).values(credits=Store.credits - 1)
    )
    if done.rowcount != 1:
        return False
    session.add(CreditEntry(store_id=store_id, delta=-1, reason="processamento", job_id=job_id))
    return True


def add(session, store_id: int, amount: int, reason: str, job_id: str | None = None) -> None:
    session.execute(update(Store).where(Store.id == store_id).values(credits=Store.credits + amount))
    session.add(CreditEntry(store_id=store_id, delta=amount, reason=reason, job_id=job_id))
