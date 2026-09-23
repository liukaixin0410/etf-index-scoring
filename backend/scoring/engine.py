# -*- coding: utf-8 -*-
"""每日评分引擎编排：纵向四维 → 横向分位 → 综合分 → 健康度/确定性/四象限/买入时机 → 落库。

读写分离：本模块只写 score_* 与 score_breakdown 表；网站 API 只读这些快照。
"""
from __future__ import annotations
import logging
from datetime import date, datetime

from app.config import INDEX_UNIVERSE, CFG
from app.database import SessionLocal, init_db
from app import models as M
from . import features as FT
from . import technical as TEC
from . import valuation as VAL
from . import fund_flow as FF
from . import macro as MAC
from . import horizontal as HOR
from . import certainty as CER
from . import strategy as STR
from . import bargain as BAR
from . import health as HLTH
from . import etf_quality as ETFQ
from .common import cross_rank_score, clamp, grade_label, confidence_label

log = logging.getLogger("etf.engine")

DIM_LABELS = {"valuation": "估值面", "tech": "技术面", "fund": "资金面", "macro": "宏观适配性"}


def _load_macro(session) -> dict:
    row = session.query(M.MacroDaily).order_by(M.MacroDaily.trade_date.desc()).first()
    if row is None:
        return {}
    return {
        "cn_10y": float(row.cn_10y) if row.cn_10y is not None else None,
        "us_10y": float(row.us_10y) if row.us_10y is not None else None,
        "fx_usd_cny": float(row.fx_usd_cny) if row.fx_usd_cny is not None else None,
        "qvix": float(row.qvix) if row.qvix is not None else None,
        "hk_vol_20d": float(row.hk_vol_20d) if row.hk_vol_20d is not None else None,
        "us_vol_20d": float(row.us_vol_20d) if row.us_vol_20d is not None else None,
        "fx_fresh": False,
    }


def _build_all_features(session, macro: dict) -> list[dict]:
    feats = []
    for item in INDEX_UNIVERSE:
        bars = FT.load_bars_df(session, item["code"])
        val = FT.load_valuation_df(session, item["code"])
        etf_hist = FT.load_etf_history(session, item["code"])
        f = FT.compute_index_features(item, bars, val, etf_hist, macro)
        if f is None:
            log.warning("指数 %s 特征不足，跳过", item["code"])
            continue
        feats.append(f)
    return feats


def _momentum_scores(feats: list[dict]) -> dict:
    """同市场动量横截面排名分（注入技术面 momentum 子项）。"""
    out = {}
    markets = {}
    for f in feats:
        markets.setdefault(f["market"], []).append(f)
    for mkt, peers in markets.items():
        peer_vals = [p.get("momentum_raw") for p in peers]
        for p in peers:
            out[p["code"]] = cross_rank_score(p.get("momentum_raw"), peer_vals, True)
    return out


def _weighted_vertical(dims: dict, itype: str) -> tuple[float, int]:
    """按五类指数档案权重合成纵向分；缺失维度权重重分配。"""
    prof = CFG["type_profiles"][itype]
    keys = {"valuation": "valuation", "tech": "tech", "fund": "fund", "macro": "macro"}
    num = 0.0
    ws = 0.0
    missing = 0
    for dim_key, cfg_key in keys.items():
        score = dims.get(dim_key, {}).get("score")
        w = prof[cfg_key]
        if score is None:
            missing += 1
            continue
        num += score * w
        ws += w
    return (round(num / ws, 2) if ws > 0 else None), missing


def run_engine(run_date: date | None = None) -> dict:
    init_db()
    run_date = run_date or date.today()
    session = SessionLocal()
    failed = []
    try:
        macro = _load_macro(session)
        feats = _build_all_features(session, macro)
        if not feats:
            log.error("无可用特征，终止评分")
            return {"indexes": 0, "etfs": 0}
        mom_scores = _momentum_scores(feats)
        horiz = HOR.compute_horizontal(feats)

        results = []
        for f in feats:
            code = f["code"]
            try:
                v_dim = VAL.score_valuation(f)
                t_dim = TEC.score_technical(f, mom_scores.get(code))
                f_dim = FF.score_fund_flow(f)
                m_dim = MAC.score_macro(f, macro)
                dims = {"valuation": v_dim, "tech": t_dim, "fund": f_dim, "macro": m_dim}
                vertical, v_missing = _weighted_vertical(dims, f["type"])
                h_dim = horiz.get(code, {})
                horizontal = h_dim.get("score")

                comp = CFG["score_composition"]
                total = None
                if vertical is not None and horizontal is not None:
                    total = round(vertical * comp["vertical_weight"] +
                                  horizontal * comp["horizontal_weight"], 2)

                # 健康度（A股；数据不足则不罚）
                health = HLTH.check_health(f["market"])
                if health["penalty"] and total is not None:
                    total = clamp(total - health["penalty_score"])

                # 确定性 + 四象限
                cert = CER.compute_certainty(f, m_dim)
                quadrant = STR.assign_quadrant(total if total is not None else 0,
                                               cert["certainty"])
                quadrant = STR.apply_health_lock(quadrant, health)
                signal = STR.valuation_momentum_signal(f)
                barg = BAR.score_bargain(f)

                missing_count = (v_dim["missing_count"] + t_dim["missing_count"] +
                                 f_dim["missing_count"] + m_dim["missing_count"] +
                                 h_dim.get("missing_count", 0) + v_missing)
                conf_key, conf_text = confidence_label(missing_count)

                results.append({
                    "f": f, "dims": dims, "vertical": vertical,
                    "horizontal": horizontal, "total": total, "health": health,
                    "cert": cert, "quadrant": quadrant, "signal": signal,
                    "bargain": barg, "missing_count": missing_count,
                    "confidence": conf_key, "conf_text": conf_text,
                    "h_gate": h_dim.get("gate_note", ""),
                    "h_dim_indicators": h_dim.get("indicators", []),
                })
            except Exception as e:  # noqa: BLE001
                log.exception("指数 %s 评分失败: %s", code, e)
                failed.append(code)

        # 排名：全市场 + 同市场
        scored = [r for r in results if r["total"] is not None]
        order_all = sorted(scored, key=lambda r: -r["total"])
        for i, r in enumerate(order_all, 1):
            r["rank_all"] = i
        for mkt in {r["f"]["market"] for r in scored}:
            sub = sorted([r for r in scored if r["f"]["market"] == mkt],
                         key=lambda r: -r["total"])
            for i, r in enumerate(sub, 1):
                r["rank_market"] = i

        _persist_index_scores(session, run_date, results)
        etfs_scored = _persist_etf_scores(session, run_date, results)

        _write_run_log(session, run_date, len(scored), etfs_scored, failed, results)
        session.commit()
        log.info("===== 评分完成：指数 %d，ETF %d，失败 %d =====",
                 len(scored), etfs_scored, len(failed))
        return {"indexes": len(scored), "etfs": etfs_scored, "failed": failed}
    finally:
        session.close()


def _persist_index_scores(session, run_date, results) -> None:
    session.query(M.IndexScoreDaily).filter_by(score_date=run_date).delete()
    session.query(M.ScoreBreakdown).filter_by(score_date=run_date, target_type="index").delete()

    for r in results:
        f = r["f"]
        row = M.IndexScoreDaily(
            index_code=f["code"], index_name=f["name"], score_date=run_date,
            total_score=r["total"], vertical_score=r["vertical"],
            horizontal_score=r["horizontal"],
            valuation_score=r["dims"]["valuation"]["score"],
            tech_score=r["dims"]["tech"]["score"],
            fund_score=r["dims"]["fund"]["score"],
            macro_score=r["dims"]["macro"]["score"],
            health_penalty=r["health"]["penalty"], health_status=r["health"]["status"],
            certainty_factor=r["cert"]["certainty"],
            strategy_quadrant=r["quadrant"]["name"],
            position_advice=r["quadrant"]["position"],
            bargain_score=r["bargain"]["score"],
            bargain_safety=r["bargain"]["safety"],
            bargain_oversold=r["bargain"]["oversold"],
            bargain_capital=r["bargain"]["capital"],
            bargain_grade=r["bargain"]["grade"],
            rank_all=r.get("rank_all"), rank_market=r.get("rank_market"),
            source_tags=[], quadrant_signal=r["signal"]["name"],
            grade_label=grade_label(r["total"]),
            confidence=r["confidence"], missing_count=r["missing_count"],
        )
        session.add(row)

        for dim_key, dim in r["dims"].items():
            for ind in dim.get("indicators", []):
                session.add(M.ScoreBreakdown(
                    score_date=run_date, target_type="index", target_code=f["code"],
                    dimension=DIM_LABELS.get(dim_key, dim_key), indicator=ind["label"],
                    raw_value=ind["raw_value"][:200], sub_score=ind["sub_score"],
                    weight=ind["weight"], contribution=ind["contribution"],
                    missing=ind["missing"],
                ))
        for ind in r.get("h_dim_indicators", []):
            session.add(M.ScoreBreakdown(
                score_date=run_date, target_type="index", target_code=f["code"],
                dimension="横向竞争力", indicator=ind["label"], raw_value=ind["raw_value"][:200],
                sub_score=ind["sub_score"], weight=ind["weight"],
                contribution=ind["contribution"], missing=ind["missing"]))


def _persist_etf_scores(session, run_date, results) -> int:
    session.query(M.EtfScoreDaily).filter_by(score_date=run_date).delete()
    session.query(M.ScoreBreakdown).filter_by(score_date=run_date, target_type="etf").delete()

    index_total = {r["f"]["code"]: r["total"] for r in results}
    index_cert = {r["f"]["code"]: r["cert"]["certainty"] for r in results}
    index_health = {r["f"]["code"]: r["health"] for r in results}

    # 当日快照
    snaps = session.query(M.EtfSpotSnapshot).filter_by(snapshot_date=run_date).all()
    if not snaps:
        latest_date = session.query(M.EtfSpotSnapshot.snapshot_date)\
            .order_by(M.EtfSpotSnapshot.snapshot_date.desc()).first()
        if latest_date:
            snaps = session.query(M.EtfSpotSnapshot).filter_by(
                snapshot_date=latest_date[0]).all()
    infos = {e.etf_code: e for e in session.query(M.EtfInfo).all()}

    count = 0
    for s in snaps:
        info = infos.get(s.etf_code)
        if info is None:
            continue
        idx_code = info.index_code
        idx_total = index_total.get(idx_code)
        etf = {
            "fund_scale_yi": float(s.total_mv) / 1e8 if s.total_mv else None,
            "turnover": float(s.turnover) if s.turnover is not None else None,
            "premium": float(s.premium) if s.premium is not None else None,
            "spread_bp": float(s.spread_bp) if s.spread_bp is not None else None,
            "etf_type": info.etf_type, "market": info.market,
        }
        qdim = ETFQ.score_etf_quality(etf)
        quality = qdim["score"]
        cb = qdim["circuit"]

        etf_total = None
        if idx_total is not None and quality is not None:
            comp = CFG["score_composition"]
            etf_total = round(idx_total * comp["etf_index_weight"] +
                              quality * comp["etf_quality_weight"], 2)

        # ETF 策略象限：用 ETF 自身综合分 + 跟踪指数的确定性系数（时机是资产/市场层面）
        cert_val = index_cert.get(idx_code)
        quad = STR.assign_quadrant(etf_total if etf_total is not None else 0,
                                   cert_val if cert_val is not None else 0)
        # 底层健康度锁定随指数（A股底层健康问题同样约束跟踪它的 ETF）
        quad = STR.apply_health_lock(quad, index_health.get(idx_code, {}))
        premium_status = cb["status"]
        if cb.get("force") and etf_total is not None:
            etf_total = min(etf_total, float(cb["force_score"]))
            quad = {"name": CFG["qdii_circuit_breaker"]["forced_quadrant"],
                    "position": CFG["qdii_circuit_breaker"]["forced_position"]}

        row = M.EtfScoreDaily(
            etf_code=s.etf_code, etf_name=s.etf_name, index_code=idx_code,
            score_date=run_date, fund_quality_score=quality,
            etf_total_score=etf_total, premium=etf["premium"],
            premium_status=premium_status, spread_bp=etf["spread_bp"],
            spread_status=qdim["spread_status"], turnover=etf["turnover"],
            strategy_quadrant=quad["name"], position_advice=quad["position"],
            grade_label=grade_label(etf_total), confidence="mid",
            missing_count=qdim["missing_count"],
        )
        session.add(row)
        for ind in qdim.get("indicators", []):
            session.add(M.ScoreBreakdown(
                score_date=run_date, target_type="etf", target_code=s.etf_code,
                dimension="基金质量", indicator=ind["label"], raw_value=ind["raw_value"][:200],
                sub_score=ind["sub_score"], weight=ind["weight"],
                contribution=ind["contribution"], missing=ind["missing"]))
        count += 1
    return count


def _write_run_log(session, run_date, n_idx, n_etf, failed, results) -> None:
    session.query(M.PipelineRunLog).filter_by(run_date=run_date).delete()
    conf = "high"
    if results:
        worst = max(r["missing_count"] for r in results)
        conf = confidence_label(worst)[0]
    session.add(M.PipelineRunLog(
        run_date=run_date, started_at=datetime.now(), finished_at=datetime.now(),
        status="success" if not failed else "partial", indexes_scored=n_idx,
        etfs_scored=n_etf, failed_items=failed, data_confidence=conf,
        message=f"指数{n_idx} ETF{n_etf}",
    ))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s | %(message)s")
    run_engine()
