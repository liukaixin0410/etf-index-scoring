"""SQLAlchemy 引擎与会话（SQLite / PostgreSQL 通用）。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from .config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_columns(models)


def _ensure_columns(models):
    """轻量迁移：已存在表补充模型新增列（SQLite/PostgreSQL 通用 ADD COLUMN）。

    create_all 只建新表、不会给旧表加列；这里按模型定义补齐缺失列。
    新增列均为可空类型，直接 ADD COLUMN 即可，无需回填默认值。
    """
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as conn:
        for tname, table in models.Base.metadata.tables.items():
            if not insp.has_table(tname):
                continue
            existing = {c["name"] for c in insp.get_columns(tname)}
            for col in table.columns:
                if col.name not in existing:
                    coltype = col.type.compile(engine.dialect)
                    conn.execute(text(f"ALTER TABLE {tname} ADD COLUMN {col.name} {coltype}"))
