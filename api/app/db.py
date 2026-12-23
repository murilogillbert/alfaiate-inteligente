from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
if engine.dialect.name == "sqlite":
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    from . import models  # noqa: F401  registra as tabelas

    for folder in (config.UPLOADS, config.PRODUCTS, config.RESULTS):
        folder.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
