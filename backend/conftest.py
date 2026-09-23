# -*- coding: utf-8 -*-
"""pytest 全局夹具：确保 backend 目录在 sys.path 上，并提供数据库会话。"""
import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(scope="session")
def db():
    """返回已落库评分数据的数据库会话；若尚未采集/评分则跳过依赖数据库的用例。"""
    from app.database import SessionLocal, init_db
    from app import models as M

    init_db()
    session = SessionLocal()
    try:
        n_idx = session.query(M.IndexScoreDaily).count()
        n_etf = session.query(M.EtfScoreDaily).count()
        if n_idx == 0 and n_etf == 0:
            pytest.skip("数据库尚无评分结果（先运行 pipeline.collect 与 scoring.engine）")
        yield session
    finally:
        session.close()
