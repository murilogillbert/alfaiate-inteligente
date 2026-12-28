from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from . import config

_options = {"pool_pre_ping": True}
if config.DATABASE_URL.startswith("postgresql"):
    if config.SERVERLESS:
        _options["poolclass"] = NullPool  # cada instância é efêmera; quem faz o pool é o Supabase
    if ":6543/" in config.DATABASE_URL:  # pooler em modo transação não aceita comandos preparados
        _options["connect_args"] = {"prepare_threshold": None}
engine = create_engine(config.DATABASE_URL, **_options)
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
    if engine.dialect.name == "postgresql":
        _lock_tables()


def _lock_tables() -> None:
    """O Supabase publica o esquema "public" numa API própria. Com RLS ligado e nenhuma regra,
    essa API não lê nem grava nada; o sistema, dono das tabelas, não é afetado."""
    query = text("SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(:name)")
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            if not connection.scalar(query, {"name": table.name}):
                connection.execute(text(f'ALTER TABLE "{table.name}" ENABLE ROW LEVEL SECURITY'))
