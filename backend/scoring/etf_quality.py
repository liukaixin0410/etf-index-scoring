# -*- coding: utf-8 -*-
"""ETF 基金质量分：十项子指标 + 买卖价差差异化阈值 + QDII 高溢价熔断判定。"""
from __future__ import annotations
import math

from app.config import CFG
from .common import clamp, Indicator, aggregate_dimension


def _scale_score(scale_yi):
    if scale_yi is None:
        return None
    rules = CFG["etf_quality"]["scale_rules"]
    if scale_yi < rules["zero_below_yi"]:
        return 0.0
    if scale_yi < rules["low_below_yi"]:
        return 45.0
    if scale_yi < 10:
        return 60.0
    if scale_yi < 50:
        return 75.0
    if scale_yi < 200:
        return 88.0
    return 95.0


def _liquidity_score(turnover):
    if turnover is None:
        return None
    if turnover >= 2e9:
        return 95.0
    if turnover >= 5e8:
        return 85.0
    if turnover >= 1e8:
        return 72.0
    if turnover >= 3e7:
        return 58.0
    if turnover >= 1e7:
        return 42.0
    if turnover >= 5e6:
        return 30.0
    return 15.0


def _premium_score(premium):
    if premium is None:
        return None
    a = abs(premium)
    if a <= 0.003:
        return 95.0
    if a <= 0.005:
        return 85.0
    if a <= 0.01:
        return 70.0
    if a <= 0.02:
        return 52.0
    if a <= 0.03:
        return 38.0
    if a <= 0.05:
        return 22.0
    return 10.0


def _spread_score(spread_bp, etf_type):
    """买卖价差差异化阈值扣分。返回 (score, status, note)。

    扣分 = floor(超出BP / step_bp) × deduct_points，即"每超 step_bp 个 BP 扣 deduct_points 分"。
    """
    thr = CFG["etf_quality"]["spread_thresholds"].get(etf_type,
          CFG["etf_quality"]["spread_thresholds"]["cn_sector"])
    limit = thr["limit_bp"]
    step = thr.get("step_bp", thr.get("step", 1)) or 1
    per = thr.get("deduct_points", thr.get("per_bp", 1))
    if spread_bp is None:
        return None, "数据不足", "价差数据缺失"
    note = f"{spread_bp:.1f}BP / 阈值{limit}BP"
    if per == 0 or step == 0:
        return 90.0, "仅标注", note + "（QDII美股暂不扣分）"
    if spread_bp <= limit:
        return 92.0, "正常", note
    excess = spread_bp - limit
    deduct = math.floor(excess / step) * per
    return clamp(100.0 - deduct, 0, 100), ("警告" if deduct > 0 else "正常"), note + f"，扣{deduct}分"


def circuit_breaker(premium):
    """QDII 高溢价熔断：返回 status / force_score / extreme 标志。"""
    cb = CFG["qdii_circuit_breaker"]
    if premium is None:
        return {"status": "正常", "force": False, "cap_quality": False, "extreme": False}
    a = abs(premium)
    if a > cb["extreme_at"]:
        return {"status": "极端溢价", "force": True, "cap_quality": True, "extreme": True,
                "force_score": cb["force_score"]}
    if a > cb["force_below_at"]:
        return {"status": "熔断回避", "force": True, "cap_quality": True, "extreme": False,
                "force_score": cb["force_score"]}
    if a > cb["cap_quality_at"]:
        return {"status": "警告", "force": False, "cap_quality": True, "extreme": False,
                "cap_score": cb["cap_quality_score"]}
    return {"status": "正常", "force": False, "cap_quality": False, "extreme": False}


def score_etf_quality(etf: dict) -> dict:
    """etf: 含 fund_scale_yi/turnover/premium/spread_bp/etf_type/market/fee_rate/age_years 等。"""
    w = CFG["etf_quality"]["weights"]
    is_overseas = etf.get("market") in ("港股", "美股", "海外")

    scale_s = _scale_score(etf.get("fund_scale_yi"))
    liq_s = _liquidity_score(etf.get("turnover"))
    prem_s = _premium_score(etf.get("premium"))
    spread_s, spread_status, spread_note = _spread_score(etf.get("spread_bp"), etf.get("etf_type"))

    indicators = [
        Indicator("scale", "基金规模", scale_s, w["scale"],
                  raw=f"{etf.get('fund_scale_yi'):.1f}亿" if etf.get('fund_scale_yi') is not None else "",
                  missing=scale_s is None),
        Indicator("liquidity", "流动性(成交额)", liq_s, w["liquidity"],
                  raw=f"日均成交额 {etf.get('turnover')/1e8:.2f}亿" if etf.get('turnover') is not None else "",
                  missing=liq_s is None),
        Indicator("premium", "折溢价率", prem_s, w["premium"],
                  raw=f"溢价 {etf.get('premium')*100:+.2f}%" if etf.get('premium') is not None else "",
                  missing=prem_s is None),
        Indicator("tracking_error", "跟踪误差", None, w["tracking_error"],
                  raw="跟踪误差·数据源未接入", missing=True),
        # 份额变化：上线初期/海外缺失 → 权重重分配
        Indicator("share_change", "份额变化", None, w["share_change"],
                  raw=("海外无份额序列" if is_overseas else "份额快照积累中"), missing=True),
        Indicator("fee_rate", "综合费率", None, w["fee_rate"],
                  raw="费率·数据源未接入", missing=True),
        Indicator("age", "成立年限", None, w["age"],
                  raw="成立日期·数据源未接入", missing=True),
        Indicator("spread", f"买卖价差({spread_status})", spread_s, w["spread"],
                  raw=spread_note, missing=spread_s is None),
        Indicator("institutional", "机构持有比例",
                  float(CFG["etf_quality"]["institutional_missing_score"]), w["institutional"],
                  raw="半年报披露·置中性50分"),
        Indicator("t0_volatility", "T+0波动附加",
                  70.0 if is_overseas else None, w["t0_volatility"],
                  raw="T+0 可交易" if is_overseas else "A股不适用",
                  missing=not is_overseas),
    ]
    dim = aggregate_dimension(indicators)

    # 3%~5% 溢价：基金质量分封顶 70
    cb = circuit_breaker(etf.get("premium"))
    if cb.get("cap_quality") and not cb.get("force") and dim["score"] is not None:
        dim["score"] = min(dim["score"], float(cb.get("cap_score", 70)))
    dim["circuit"] = cb
    dim["spread_status"] = spread_status
    dim["indicators"] = dim["indicators"]
    return dim
