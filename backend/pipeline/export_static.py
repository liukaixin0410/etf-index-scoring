# -*- coding: utf-8 -*-
"""导出静态站点 API 快照到前端 dist/api（Netlify 等纯静态托管使用）。

数据为导出时点的每日评分快照：榜单/详情/说明全量 JSON 化，
前端配合 netlify.toml 的 rewrite 规则以 /api/... 路径访问。

用法（先 npm run build 生成 dist）：
    cd backend && /usr/bin/python3 -m pipeline.export_static ../frontend/dist
"""
from __future__ import annotations
import json
import logging
import os
import sys

from fastapi.testclient import TestClient

from app.config import INDEX_UNIVERSE
from app.database import SessionLocal
from app import models as M
from app.main import app

log = logging.getLogger("etf.export")


def main(dist_dir: str) -> None:
    api_dir = os.path.join(dist_dir, "api")
    os.makedirs(os.path.join(api_dir, "index"), exist_ok=True)
    os.makedirs(os.path.join(api_dir, "etf"), exist_ok=True)
    client = TestClient(app)

    def dump(rel_path: str, resp) -> int:
        if resp.status_code != 200:
            log.warning("导出失败 %s -> HTTP %s", rel_path, resp.status_code)
            return 0
        full = os.path.join(api_dir, rel_path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            json.dump(resp.json(), f, ensure_ascii=False, separators=(",", ":"))
        return len(resp.content)

    n_top = dump("top.json", client.get(
        "/api/top", params={"view": "compare", "strategy": "all", "limit": 2000}))
    n_about = dump("about.json", client.get("/api/about"))

    n_idx = 0
    for item in INDEX_UNIVERSE:
        code = item["code"]
        if dump(os.path.join("index", f"{code}.json"), client.get(f"/api/index/{code}")):
            n_idx += 1

    session = SessionLocal()
    try:
        etf_codes = [r[0] for r in session.query(M.EtfInfo.etf_code).distinct()]
    finally:
        session.close()
    n_etf = 0
    for code in etf_codes:
        if dump(os.path.join("etf", f"{code}.json"), client.get(f"/api/etf/{code}")):
            n_etf += 1

    log.info("静态快照导出完成 → %s", api_dir)
    log.info("top.json %.1f MB / about.json %d B / 指数详情 %d / ETF详情 %d",
             n_top / 1024 / 1024, n_about, n_idx, n_etf)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s | %(message)s")
    main(sys.argv[1] if len(sys.argv) > 1 else "../frontend/dist")
