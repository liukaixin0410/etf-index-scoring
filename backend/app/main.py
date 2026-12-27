# -*- coding: utf-8 -*-
"""ETF 智能评分系统 · FastAPI 只读接口层。

读写分离：本层只读取评分引擎落库的每日快照（index_score_daily /
etf_score_daily / score_breakdown 等），不做任何实时计算与写入。

接口：
  GET /api/top                    排行榜（指数/基金/综合对标 三视图 + 策略筛选 + 排序）
  GET /api/index/{code}           指数详情（评分总览 + 买入时机 + 四维 + 权重股 + 关联ETF + 计算链）
  GET /api/etf/{code}             基金详情（质量分 + 拆解 + 价差 + 跟踪指数简版）
  GET /api/search?q=              指数 / ETF 模糊搜索
  GET /api/about                  系统说明 / 图例 / 数据更新时间
"""
from __future__ import annotations
from datetime import date
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, desc, asc
from sqlalchemy.orm import Session

from .config import CFG, methodology_override
from .database import get_db, init_db
from . import models as M
from . import performance as PF

app = FastAPI(
    title="ETF 智能评分系统 API",
    description="基于评分体系 v5.4.2 的 ETF / 指数每日评分只读接口。",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------
# 公共映射 / 工具
# --------------------------------------------------------------------

# 策略筛选 Tab → 指数类型（index_info.index_type）
STRATEGY_TABS = {
    "all": None,
    "broad": "宽基价值型",
    "growth": "成长科技型",
    "cycle": "周期行业型",
    "overseas_value": "海外价值型",
    "overseas_growth": "海外成长型",
}

# 指数排行榜可排序字段白名单（order_by key → 列）
INDEX_ORDER_COLS = {
    "total": M.IndexScoreDaily.total_score,
    "rank": M.IndexScoreDaily.rank_all,
    "certainty": M.IndexScoreDaily.certainty_factor,
    "valuation": M.IndexScoreDaily.valuation_score,
    "tech": M.IndexScoreDaily.tech_score,
    "fund": M.IndexScoreDaily.fund_score,
    "macro": M.IndexScoreDaily.macro_score,
    "vertical": M.IndexScoreDaily.vertical_score,
    "horizontal": M.IndexScoreDaily.horizontal_score,
    "bargain": M.IndexScoreDaily.bargain_score,
}
ETF_ORDER_COLS = {
    "total": M.EtfScoreDaily.etf_total_score,
    "quality": M.EtfScoreDaily.fund_quality_score,
    "premium": M.EtfScoreDaily.premium,
    "spread": M.EtfScoreDaily.spread_bp,
    "turnover": M.EtfScoreDaily.turnover,
}

_QUAD_COLOR = {q["name"]: q.get("color", "#888") for q in CFG["strategy"]["quadrants"].values()}
_GRADE_COLOR = {g["label"]: g["color"] for g in CFG["grades"]}

# 溢价状态 → 前端展示符号
PREMIUM_BADGE = {
    "正常": {"emoji": "✅", "text": "可买", "tone": "success"},
    "警告": {"emoji": "⚠️", "text": "溢价警告", "tone": "warning"},
    "熔断回避": {"emoji": "🚫", "text": "强制回避", "tone": "error"},
    "极端溢价": {"emoji": "🚫", "text": "极端溢价·强制回避", "tone": "error"},
}


def _f(v) -> Optional[float]:
    """Decimal / None → float / None（保留两位）。"""
    if v is None:
        return None
    return round(float(v), 2)


def _d(v) -> Optional[str]:
    """date → ISO 字符串。"""
    return v.isoformat() if v is not None else None


def _quad_color(name: Optional[str]) -> Optional[str]:
    return _QUAD_COLOR.get(name) if name else None


def _grade_color(name: Optional[str]) -> Optional[str]:
    return _GRADE_COLOR.get(name) if name else None


def _premium_badge(status: Optional[str]) -> dict:
    b = PREMIUM_BADGE.get(status or "正常", PREMIUM_BADGE["正常"])
    return {"status": status or "正常", **b}


def _latest_date(db: Session, model) -> Optional[date]:
    return db.query(func.max(model.score_date)).scalar()


@app.on_event("startup")
def _startup():
    init_db()


# --------------------------------------------------------------------
# 序列化
# --------------------------------------------------------------------

def _index_item(row: M.IndexScoreDaily, info: Optional[M.IndexInfo],
                best_etf: Optional[dict], ann: Optional[dict] = None) -> dict:
    ann = ann or {}
    return {
        "rank": row.rank_all,
        "rank_market": row.rank_market,
        "index_code": row.index_code,
        "index_name": row.index_name,
        "index_type": info.index_type if info else None,
        "market": info.market if info else None,
        "asset_class": info.asset_class if info else None,
        "total_score": _f(row.total_score),
        "vertical_score": _f(row.vertical_score),
        "horizontal_score": _f(row.horizontal_score),
        "dims": {
            "valuation": _f(row.valuation_score),
            "tech": _f(row.tech_score),
            "fund": _f(row.fund_score),
            "macro": _f(row.macro_score),
        },
        "certainty_factor": _f(row.certainty_factor),
        "strategy_quadrant": row.strategy_quadrant,
        "quadrant_color": _quad_color(row.strategy_quadrant),
        "position_advice": row.position_advice,
        "quadrant_signal": row.quadrant_signal,
        "grade_label": row.grade_label,
        "grade_color": _grade_color(row.grade_label),
        "confidence": row.confidence,
        "missing_count": row.missing_count,
        "health_penalty": bool(row.health_penalty),
        "health_status": row.health_status,
        "bargain_score": _f(row.bargain_score),
        "bargain_grade": row.bargain_grade,
        "ret_1y": ann.get(1, _f(info.ret_1y) if info else None),
        **{
            f"ret_{n}y": (
                ann.get(n) if ann.get(n) is not None
                else (_f(getattr(info, f"ret_{n}y", None)) if info else None)
            )
            for n in range(2, 21)
        },
        "best_etf": best_etf,
        "score_date": _d(row.score_date),
    }


def _etf_item(row: M.EtfScoreDaily, info: Optional[M.EtfInfo],
              index_name: Optional[str], index_type: Optional[str] = None,
              ann: Optional[dict] = None, own_ann: Optional[dict] = None) -> dict:
    badge = _premium_badge(row.premium_status)
    ann = ann or {}
    own_ann = own_ann or {}
    # 近 1 年优先 ETF 自身（N 年前 1 月首个交易日至最新）；自身日线停更时回退跟踪指数；
    # 2~20 年始终优先跟踪指数（规避 ETF 历史价格断层）；未传实时值时回退采集落库字段。
    own_1y = own_ann.get(1)
    if own_1y is None:
        own_1y = ann.get(1)
    ret_fields = {"ret_1y": own_1y if own_1y is not None
                  else (_f(info.ret_1y) if info else None)}
    for n in range(2, 21):
        v = ann.get(n)
        if v is None and n in (3, 5, 10) and info is not None:
            v = _f(getattr(info, f"ret_{n}y", None))
        ret_fields[f"ret_{n}y"] = v
    return {
        "etf_code": row.etf_code,
        "etf_name": row.etf_name,
        "index_code": row.index_code,
        "index_name": index_name,
        "index_type": index_type,
        "etf_type": info.etf_type if info else None,
        "market": info.market if info else None,
        "fund_scale": _f(info.fund_scale) if info else None,
        **ret_fields,
        "fund_quality_score": _f(row.fund_quality_score),
        "etf_total_score": _f(row.etf_total_score),
        "premium": _f(row.premium),
        "premium_pct": round(float(row.premium) * 100, 2) if row.premium is not None else None,
        "premium_status": row.premium_status,
        "premium_badge": badge,
        "spread_bp": _f(row.spread_bp),
        "spread_status": row.spread_status,
        "turnover": _f(row.turnover),
        "strategy_quadrant": row.strategy_quadrant,
        "quadrant_color": _quad_color(row.strategy_quadrant),
        "position_advice": row.position_advice,
        "grade_label": row.grade_label,
        "grade_color": _grade_color(row.grade_label),
        "confidence": row.confidence,
        "missing_count": row.missing_count,
        "score_date": _d(row.score_date),
    }


def _best_etf_map(db: Session, score_date: date) -> dict:
    """每个指数当日最佳（ETF综合分最高）ETF。"""
    rows = db.query(M.EtfScoreDaily).filter_by(score_date=score_date).all()
    best = {}
    for r in rows:
        if r.etf_total_score is None:
            continue
        cur = best.get(r.index_code)
        if cur is None or float(r.etf_total_score) > float(cur.etf_total_score):
            best[r.index_code] = r
    out = {}
    for code, r in best.items():
        badge = _premium_badge(r.premium_status)
        out[code] = {
            "etf_code": r.etf_code,
            "etf_name": r.etf_name,
            "etf_total_score": _f(r.etf_total_score),
            "fund_quality_score": _f(r.fund_quality_score),
            "premium_status": r.premium_status,
            "badge": badge,
        }
    return out


# --------------------------------------------------------------------
# GET /api/top
# --------------------------------------------------------------------

def _index_ann_map(db: Session, codes: list, idx_infos: dict) -> dict:
    """批量计算每只指数近 1~20 年年化（小数）。

    一次 IN 查询日线并分组，避免逐指数查询；库内缺某年限时，1/3/5/10 用
    index_info（采集时已由 ann_proxy 补齐海外指数）回填，其余年限保持 None。
    口径：N 年前 1 月首个交易日收盘 → 最新交易日（含今年），按 N 年复利开方。
    """
    grouped: dict = {c: [] for c in codes}
    if codes:
        q = (db.query(M.IndexDailyBar.index_code, M.IndexDailyBar.trade_date,
                      M.IndexDailyBar.close)
             .filter(M.IndexDailyBar.index_code.in_(codes))
             .order_by(M.IndexDailyBar.trade_date))
        for c, d, cl in q:
            grouped[c].append((d, cl))
    out: dict = {}
    proxy_map = PF._index_proxy_map()
    for c in codes:
        hs = PF.multi_horizon_stats(grouped.get(c, []))
        vals = {h["years"]: h["annual_return"] for h in hs}
        info = idx_infos.get(c)
        proxy = proxy_map.get(c)
        proxy_vals = PF.proxy_annualized(proxy) if proxy else None
        for n in PF.HORIZONS:
            if vals.get(n) is not None:
                continue
            v = proxy_vals.get(n) if proxy_vals else None
            if v is None and n in (1, 3, 5, 10) and info is not None:
                # 实时代理取不到时，回退采集时落库的值
                v = _f(getattr(info, f"ret_{n}y", None))
            vals[n] = v
        out[c] = vals
    return out


def _etf_own_ann_map(db: Session, etf_codes: list) -> dict:
    """批量计算每只 ETF 自身近 1~20 年年化（小数）。

    近 1 年排行榜口径用 ETF 自身价格；2~20 年由调用方改用跟踪指数。
    与 _index_ann_map 共用同一「N 年前 1 月首个交易日至最新」口径，一次 IN 查询分组。
    """
    grouped: dict = {c: [] for c in etf_codes}
    if etf_codes:
        q = (db.query(M.EtfDailyBar.etf_code, M.EtfDailyBar.trade_date,
                      M.EtfDailyBar.close)
             .filter(M.EtfDailyBar.etf_code.in_(etf_codes))
             .order_by(M.EtfDailyBar.trade_date))
        for c, d, cl in q:
            grouped[c].append((d, cl))

        # ETF 自身日线停更（快照源故障等）时，近 1 年置空，由调用方回退跟踪指数
        etf_to_idx = dict(
            db.query(M.EtfInfo.etf_code, M.EtfInfo.index_code)
            .filter(M.EtfInfo.etf_code.in_(etf_codes)).all())
        etf_last = dict(
            db.query(M.EtfDailyBar.etf_code, func.max(M.EtfDailyBar.trade_date))
            .filter(M.EtfDailyBar.etf_code.in_(etf_codes))
            .group_by(M.EtfDailyBar.etf_code).all())
        idx_codes = sorted({ic for ic in etf_to_idx.values() if ic})
        idx_last = dict(
            db.query(M.IndexDailyBar.index_code, func.max(M.IndexDailyBar.trade_date))
            .filter(M.IndexDailyBar.index_code.in_(idx_codes))
            .group_by(M.IndexDailyBar.index_code).all()) if idx_codes else {}
    else:
        etf_to_idx, etf_last, idx_last = {}, {}, {}

    out = {}
    for c in etf_codes:
        hs = PF.multi_horizon_stats(grouped.get(c, []))
        vals = {h["years"]: h["annual_return"] for h in hs}
        if PF._is_stale(etf_last.get(c), idx_last.get(etf_to_idx.get(c))):
            vals[1] = None
        out[c] = vals
    return out


@app.get("/api/top", tags=["排行榜"])
def get_top(
    view: str = Query("index", description="视图：index 指数视角 / etf 基金视角 / compare 综合对标"),
    strategy: str = Query("all", description="策略筛选：all/broad/growth/cycle/overseas_value/overseas_growth"),
    order_by: str = Query("total", description="排序字段"),
    order_dir: str = Query("desc", description="排序方向：desc/asc"),
    limit: int = Query(None, description="返回条数，默认 20"),
    db: Session = Depends(get_db),
):
    """排行榜：三视图 + 五类策略筛选 + 列头排序。"""
    limit = limit or CFG.get("ranking", {}).get("default_limit", 20)
    limit = max(1, min(limit, 5000))
    itype = STRATEGY_TABS.get(strategy)
    direction = desc if order_dir.lower() != "asc" else asc

    idx_date = _latest_date(db, M.IndexScoreDaily)
    etf_date = _latest_date(db, M.EtfScoreDaily)

    idx_infos = {i.index_code: i for i in db.query(M.IndexInfo).all()}
    etf_infos = {e.etf_code: e for e in db.query(M.EtfInfo).all()}
    idx_name = {i.index_code: i.index_name for i in idx_infos.values()}
    idx_type = {i.index_code: i.index_type for i in idx_infos.values()}

    def _pass_strategy(code: Optional[str]) -> bool:
        if itype is None:
            return True
        return idx_type.get(code) == itype

    # ---- 指数视角 ----
    index_rows = []
    if idx_date:
        q = db.query(M.IndexScoreDaily).filter_by(score_date=idx_date)
        q = q.order_by(direction(INDEX_ORDER_COLS.get(order_by, INDEX_ORDER_COLS["total"])))
        best = _best_etf_map(db, idx_date)
        score_codes = [r.index_code for r in
                       db.query(M.IndexScoreDaily.index_code)
                         .filter_by(score_date=idx_date).all()]
        ann_map = _index_ann_map(db, score_codes, idx_infos)
        for r in q.all():
            if not _pass_strategy(r.index_code):
                continue
            index_rows.append(_index_item(r, idx_infos.get(r.index_code),
                                          best.get(r.index_code),
                                          ann_map.get(r.index_code)))

    # ---- 基金视角 ----
    etf_rows = []
    if etf_date:
        q = db.query(M.EtfScoreDaily).filter_by(score_date=etf_date)
        q = q.order_by(direction(ETF_ORDER_COLS.get(order_by, ETF_ORDER_COLS["total"])))
        etf_orm = [r for r in q.all() if _pass_strategy(r.index_code)]
        # 长年限年化复用跟踪指数的批量计算（2~20 年），按 index_code 去重；
        # 近 1 年用 ETF 自身日线按「今年首个交易日至最新」实时批量计算。
        etf_idx_codes = sorted({r.index_code for r in etf_orm if r.index_code})
        etf_ann_map = _index_ann_map(db, etf_idx_codes, idx_infos)
        etf_own_map = _etf_own_ann_map(db, [r.etf_code for r in etf_orm])
        for r in etf_orm:
            etf_rows.append(_etf_item(r, etf_infos.get(r.etf_code),
                                      idx_name.get(r.index_code),
                                      idx_type.get(r.index_code),
                                      etf_ann_map.get(r.index_code),
                                      etf_own_map.get(r.etf_code)))

    index_rows = index_rows[:limit]
    etf_rows = etf_rows[:limit]

    # 顶部横幅：当日最高综合分指数
    banner = None
    if index_rows:
        top = max([x for x in index_rows if x["total_score"] is not None],
                  key=lambda x: x["total_score"], default=None)
        if top:
            banner = {
                "index_code": top["index_code"], "index_name": top["index_name"],
                "total_score": top["total_score"],
                "strategy_quadrant": top["strategy_quadrant"],
                "quadrant_color": top["quadrant_color"],
                "position_advice": top["position_advice"],
                "grade_label": top["grade_label"],
            }

    # 综合对标：指数好但最佳基金弱 / 熔断 的错配
    mismatches = []
    if view == "compare" and idx_date:
        best = _best_etf_map(db, idx_date)
        for r in db.query(M.IndexScoreDaily).filter_by(score_date=idx_date).all():
            if r.total_score is None or r.total_score < 65:
                continue
            b = best.get(r.index_code)
            if not b:
                continue
            weak = (b["etf_total_score"] is None or b["etf_total_score"] < 55
                    or b["premium_status"] in ("熔断回避", "极端溢价"))
            if weak:
                mismatches.append({
                    "index_code": r.index_code, "index_name": r.index_name,
                    "index_total": _f(r.total_score),
                    "best_etf_code": b["etf_code"], "best_etf_name": b["etf_name"],
                    "best_etf_total": b["etf_total_score"],
                    "premium_status": b["premium_status"],
                    "badge": b["badge"],
                })
        mismatches.sort(key=lambda x: -(x["index_total"] or 0))

    return {
        "view": view,
        "strategy": strategy,
        "order_by": order_by,
        "order_dir": "desc" if order_dir.lower() != "asc" else "asc",
        "meta": {
            "score_date": _d(idx_date),
            "etf_score_date": _d(etf_date),
            "index_count": len(index_rows),
            "etf_count": len(etf_rows),
            "strategy_tabs": [
                {"key": k, "label": lab} for k, lab in [
                    ("all", "全部"), ("broad", "宽基"), ("growth", "成长"),
                    ("cycle", "周期"), ("overseas_value", "海外价值"),
                    ("overseas_growth", "海外成长")]
            ],
        },
        "banner": banner,
        "indexes": index_rows if view in ("index", "compare") else [],
        "etfs": etf_rows if view in ("etf", "compare") else [],
        "mismatches": mismatches if view == "compare" else [],
    }


# --------------------------------------------------------------------
# GET /api/index/{code}
# --------------------------------------------------------------------

def _breakdown_tree(db: Session, score_date: date, target_type: str,
                    target_code: str) -> list:
    """计算链按维度分组：原始值 → 单项分 → 权重 → 加权贡献。"""
    rows = (db.query(M.ScoreBreakdown)
            .filter_by(score_date=score_date, target_type=target_type,
                       target_code=target_code)
            .order_by(M.ScoreBreakdown.id).all())
    tree = {}
    order = []
    for r in rows:
        dim = r.dimension or "其他"
        if dim not in tree:
            tree[dim] = {"dimension": dim, "indicators": []}
            order.append(dim)
        tree[dim]["indicators"].append({
            "indicator": r.indicator,
            "raw_value": r.raw_value,
            "sub_score": _f(r.sub_score),
            "weight": round(float(r.weight), 4) if r.weight is not None else None,
            "contribution": _f(r.contribution),
            "missing": bool(r.missing),
        })
    return [tree[d] for d in order]


@app.get("/api/index/{code}", tags=["详情"])
def get_index_detail(code: str, db: Session = Depends(get_db)):
    """指数详情：评分总览 / 买入时机 / 四维 / 健康度 / 权重股 / 横向排名 / 关联ETF / 计算链。"""
    info = db.query(M.IndexInfo).filter_by(index_code=code).first()
    score_date = _latest_date(db, M.IndexScoreDaily)
    row = (db.query(M.IndexScoreDaily)
           .filter_by(index_code=code, score_date=score_date).first())
    if row is None:
        # 回退到该指数最近一个有评分的日期
        row = (db.query(M.IndexScoreDaily)
               .filter_by(index_code=code)
               .order_by(M.IndexScoreDaily.score_date.desc()).first())
    if row is None:
        raise HTTPException(status_code=404, detail=f"指数 {code} 暂无评分数据")

    score_date = row.score_date

    # 前十大权重股（默认前5，可展开全部）
    comp_date = db.query(func.max(M.IndexComponents.update_date))\
        .filter_by(index_code=code).scalar()
    components = []
    if comp_date:
        comps = (db.query(M.IndexComponents)
                 .filter_by(index_code=code, update_date=comp_date)
                 .order_by(M.IndexComponents.rank_in_index.asc()).all())
        # 权重股年化/分位按完整自然年口径实时重算（复用库内复权日线），
        # 避免静态导出沿用上次完整采集时落库的滚动口径；无日线时回退落库 JSON。
        from pipeline.adapters.akshare_component import _tencent_symbol
        sym_by_idx = {i: _tencent_symbol(str(c.component_code)) for i, c in enumerate(comps)}
        syms = sorted({s for s in sym_by_idx.values() if s})
        comp_bars: dict = {s: [] for s in syms}
        if syms:
            for s, d, cl in (db.query(M.ComponentDailyBar.stock_code,
                                      M.ComponentDailyBar.trade_date,
                                      M.ComponentDailyBar.close)
                             .filter(M.ComponentDailyBar.stock_code.in_(syms))
                             .order_by(M.ComponentDailyBar.trade_date)):
                comp_bars[s].append((d, cl))
        comp_perf = {}
        for s in syms:
            hs = PF.multi_horizon_stats(comp_bars.get(s, []))
            if any(h["annual_return"] is not None for h in hs):
                comp_perf[s] = [{
                    "years": h["years"],
                    "annual_return": h["annual_return"],
                    "price_pctile": h["price_pctile"],
                    "samples": h["samples"],
                } for h in hs]
        components = [{
            "component_code": c.component_code,
            "component_name": c.component_name,
            "weight": round(float(c.weight), 4) if c.weight is not None else None,
            "rank_in_index": c.rank_in_index,
            "pe_percentile": _f(c.pe_percentile),
            "return_20d": round(float(c.return_20d), 4) if c.return_20d is not None else None,
            "day_change": round(float(c.day_change) / 100.0, 4) if c.day_change is not None else None,
            "pe": round(float(c.pe), 2) if c.pe is not None else None,
            "price": round(float(c.price), 3) if c.price is not None else None,
            "price_pctile_1y": _f(c.price_pctile_1y),
            "pe_pctile_1y": _f(c.pe_pctile_1y),
            "pb": round(float(c.pb), 2) if c.pb is not None else None,
            "pb_pctile_1y": _f(c.pb_pctile_1y),
            "is_loss": bool(c.is_loss) if c.is_loss is not None else None,
            "performance": comp_perf.get(sym_by_idx[i], c.performance),
        } for i, c in enumerate(comps)]

    # 关联 ETF（按基金质量分降序）
    etf_date = _latest_date(db, M.EtfScoreDaily)
    related = []
    if etf_date:
        q = (db.query(M.EtfScoreDaily, M.EtfInfo)
             .join(M.EtfInfo, M.EtfInfo.etf_code == M.EtfScoreDaily.etf_code, isouter=True)
             .filter(M.EtfScoreDaily.index_code == code,
                     M.EtfScoreDaily.score_date == etf_date)
             .order_by(desc(M.EtfScoreDaily.fund_quality_score)).all())
        related_codes = [s.etf_code for s, _ in q]
        related_idx_map = _index_ann_map(db, [code], {code: info})
        related_own_map = _etf_own_ann_map(db, related_codes)
        for s, einfo in q:
            related.append(_etf_item(s, einfo, row.index_name,
                                     info.index_type if info else None,
                                     related_idx_map.get(code),
                                     related_own_map.get(s.etf_code)))

    # 同市场排名上下文（全市场 / 同市场指数个数）
    market_peers = (db.query(M.IndexScoreDaily)
                    .filter_by(score_date=score_date).all())
    all_infos = {i.index_code: i for i in db.query(M.IndexInfo).all()}
    my_market = info.market if info else None
    market_universe = sum(
        1 for x in market_peers
        if (all_infos.get(x.index_code) and all_infos[x.index_code].market == my_market)
    )

    return {
        "info": {
            "index_code": code,
            "index_name": row.index_name or (info.index_name if info else code),
            "index_type": info.index_type if info else None,
            "market": info.market if info else None,
            "asset_class": info.asset_class if info else None,
            "update_date": _d(info.update_date) if info else None,
        },
        "methodology": {
            "index_full_name": info.index_full_name if info else None,
            "publisher": info.publisher if info else None,
            "base_date": info.base_date if info else None,
            "base_point": info.base_point if info else None,
            "publish_date": info.publish_date if info else None,
            "rebalance_freq": info.rebalance_freq if info else None,
            "cons_number": info.cons_number if info else None,
            "methodology": (methodology_override(code)
                            or (info.methodology if info else None)),
            "methodology_url": info.methodology_url if info else None,
        },
        "score": _index_item(row, info, None),
        "bargain": {
            "score": _f(row.bargain_score),
            "grade": row.bargain_grade,
            "safety": _f(row.bargain_safety),
            "oversold": _f(row.bargain_oversold),
            "capital": _f(row.bargain_capital),
        },
        "health": {
            "penalty": bool(row.health_penalty),
            "status": row.health_status,
        },
        "ranking": {
            "rank_all": row.rank_all,
            "rank_market": row.rank_market,
            "total_universe": len(market_peers),
            "market_universe": market_universe,
        },
        "components": components,
        "related_etfs": related,
        "performance": PF.index_performance(db, code),
        "breakdown": _breakdown_tree(db, score_date, "index", code),
        "score_date": _d(score_date),
    }


# --------------------------------------------------------------------
# GET /api/etf/{code}
# --------------------------------------------------------------------

@app.get("/api/etf/{code}", tags=["详情"])
def get_etf_detail(code: str, db: Session = Depends(get_db)):
    """基金详情：质量分 + 拆解 + 买卖价差阈值 + 跟踪指数简版。"""
    info = db.query(M.EtfInfo).filter_by(etf_code=code).first()
    score_date = _latest_date(db, M.EtfScoreDaily)
    row = (db.query(M.EtfScoreDaily)
           .filter_by(etf_code=code, score_date=score_date).first())
    if row is None:
        row = (db.query(M.EtfScoreDaily)
               .filter_by(etf_code=code)
               .order_by(M.EtfScoreDaily.score_date.desc()).first())
    if row is None:
        raise HTTPException(status_code=404, detail=f"基金 {code} 暂无评分数据")
    score_date = row.score_date

    # 买卖价差阈值对照
    spread_thr = None
    if info and info.etf_type:
        spread_thr = CFG["etf_quality"]["spread_thresholds"].get(info.etf_type)

    # 跟踪指数简版
    index_brief = None
    idx_code = row.index_code or (info.index_code if info else None)
    if idx_code:
        idx_info = db.query(M.IndexInfo).filter_by(index_code=idx_code).first()
        idx_date = _latest_date(db, M.IndexScoreDaily)
        idx_row = (db.query(M.IndexScoreDaily)
                   .filter_by(index_code=idx_code, score_date=idx_date).first())
        if idx_row:
            index_brief = {
                "index_code": idx_code,
                "index_name": idx_row.index_name,
                "index_type": idx_info.index_type if idx_info else None,
                "market": idx_info.market if idx_info else None,
                "total_score": _f(idx_row.total_score),
                "certainty_factor": _f(idx_row.certainty_factor),
                "strategy_quadrant": idx_row.strategy_quadrant,
                "quadrant_color": _quad_color(idx_row.strategy_quadrant),
                "grade_label": idx_row.grade_label,
                "grade_color": _grade_color(idx_row.grade_label),
            }

    return {
        "info": {
            "etf_code": code,
            "etf_name": row.etf_name or (info.etf_name if info else code),
            "index_code": idx_code,
            "etf_type": info.etf_type if info else None,
            "market": info.market if info else None,
            "fund_scale": _f(info.fund_scale) if info else None,
            "list_date": _d(info.list_date) if info else None,
            "fee_rate": _f(info.fee_rate) if info else None,
            "ret_1y": _f(info.ret_1y) if info else None,
            "ret_3y": _f(info.ret_3y) if info else None,
            "ret_5y": _f(info.ret_5y) if info else None,
            "ret_10y": _f(info.ret_10y) if info else None,
        },
        "score": _etf_item(row, info,
                           index_brief["index_name"] if index_brief else None,
                           index_brief["index_type"] if index_brief else None),
        "premium_badge": _premium_badge(row.premium_status),
        "spread": {
            "spread_bp": _f(row.spread_bp),
            "status": row.spread_status,
            "threshold": spread_thr,
        },
        "tracking_index": index_brief,
        "performance": PF.etf_performance(db, code),
        "breakdown": _breakdown_tree(db, score_date, "etf", code),
        "score_date": _d(score_date),
    }


# --------------------------------------------------------------------
# GET /api/search
# --------------------------------------------------------------------

@app.get("/api/search", tags=["搜索"])
def search(q: str = Query(..., min_length=1, description="关键词（名称/代码，≥2 字符实时匹配）"),
           db: Session = Depends(get_db)):
    """指数 / ETF 模糊搜索。"""
    kw = q.strip().lower()
    idx_date = _latest_date(db, M.IndexScoreDaily)
    etf_date = _latest_date(db, M.EtfScoreDaily)

    idx_scores = {}
    if idx_date:
        for r in db.query(M.IndexScoreDaily).filter_by(score_date=idx_date).all():
            idx_scores[r.index_code] = r
    etf_scores = {}
    if etf_date:
        for r in db.query(M.EtfScoreDaily).filter_by(score_date=etf_date).all():
            etf_scores[r.etf_code] = r

    indexes, etfs = [], []
    if len(kw) >= 1:
        for info in db.query(M.IndexInfo).all():
            if kw in info.index_name.lower() or kw in info.index_code.lower():
                s = idx_scores.get(info.index_code)
                indexes.append({
                    "type": "index",
                    "code": info.index_code,
                    "name": info.index_name,
                    "sub": f"{info.market or ''} · {info.index_type or ''}",
                    "score": _f(s.total_score) if s else None,
                    "quadrant": s.strategy_quadrant if s else None,
                    "quadrant_color": _quad_color(s.strategy_quadrant) if s else None,
                })
        for info in db.query(M.EtfInfo).all():
            if kw in info.etf_name.lower() or kw in info.etf_code.lower():
                s = etf_scores.get(info.etf_code)
                etfs.append({
                    "type": "etf",
                    "code": info.etf_code,
                    "name": info.etf_name,
                    "sub": f"{info.market or ''} · 跟踪 {info.index_code or ''}",
                    "score": _f(s.etf_total_score) if s else None,
                    "quadrant": s.strategy_quadrant if s else None,
                    "quadrant_color": _quad_color(s.strategy_quadrant) if s else None,
                })

    indexes.sort(key=lambda x: -(x["score"] or -1))
    etfs.sort(key=lambda x: -(x["score"] or -1))
    return {"q": q, "indexes": indexes[:8], "etfs": etfs[:8]}


# --------------------------------------------------------------------
# GET /api/about
# --------------------------------------------------------------------

@app.get("/api/about", tags=["系统"])
def about(db: Session = Depends(get_db)):
    """系统说明 / 评分图例 / 数据更新时间 / 风险提示。"""
    run = db.query(M.PipelineRunLog).order_by(M.PipelineRunLog.run_date.desc()).first()
    idx_date = _latest_date(db, M.IndexScoreDaily)
    etf_date = _latest_date(db, M.EtfScoreDaily)
    return {
        "system": "ETF 智能评分系统",
        "scoring_version": "v5.4.2",
        "api_version": "1.0.0",
        "description": "面向个人投资者的 ETF 投资决策辅助工具：综合评分回答『好不好』，确定性系数回答『时机友好吗』，四象限策略回答『现在怎么做』。",
        "formulas": [
            "指数综合分 = 纵向自身状态分 × 50% + 横向全市场竞争力分 × 50%",
            "横向竞争力分 = 四项 Percentile Rank 的算术平均",
            "ETF 综合分 = 跟踪指数综合分 × 60% + 基金质量分 × 40%",
            "确定性系数 = 0.40×趋势一致性 + 0.30×市场状态 + 0.30×历史胜率",
        ],
        "quadrants": [
            {"key": k, "name": v["name"], "position": v["position"], "color": v.get("color")}
            for k, v in CFG["strategy"]["quadrants"].items()
        ],
        "grades": CFG["grades"],
        "confidence_legend": CFG["confidence"],
        "data_update": {
            "index_score_date": _d(idx_date),
            "etf_score_date": _d(etf_date),
            "last_run": {
                "run_date": _d(run.run_date) if run else None,
                "status": run.status if run else None,
                "indexes_scored": run.indexes_scored if run else None,
                "etfs_scored": run.etfs_scored if run else None,
                "data_confidence": run.data_confidence if run else None,
                "message": run.message if run else None,
            } if run else None,
        },
        "disclaimer": (
            "⚠️ 风险提示：本系统评分仅供参考，不构成投资建议。投资有风险，入市需谨慎。"
            "QDII 高溢价 ETF 已强制熔断回避。数据来源于公开渠道，可能存在延迟或误差。"
        ),
    }


@app.get("/", tags=["系统"])
def root():
    return {"service": "ETF 智能评分系统 API", "docs": "/docs", "health": "ok"}
