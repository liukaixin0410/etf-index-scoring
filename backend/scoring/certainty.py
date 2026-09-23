# -*- coding: utf-8 -*-
"""确定性系数：0.40 趋势一致性 + 0.30 市场状态 + 0.30 历史胜率（仅用于策略分型）。"""
from __future__ import annotations

from app.config import CFG
from .common import clamp


def trend_consistency_score(f: dict) -> float:
    """估值分位 × 技术趋势 → 趋势一致性得分。"""
    tc = CFG["certainty"]["trend_consistency"]
    p = f.get("price_pct")
    trend = f.get("trend")
    if p is None:
        p = 0.5
    low = CFG["certainty"]["valuation_low"]
    high = CFG["certainty"]["valuation_high"]

    if p < low:
        if trend == "up":
            return float(tc["low_up"])
        if trend == "down":
            return float(tc["low_down"])
        return float(tc["low_range"])
    if p > high:
        if trend == "up":
            return float(tc["high_up"])
        return float(tc["high_range_down"])
    # 中性区间
    if trend == "up":
        return float(tc["mid_up"])
    if trend == "down":
        return float(tc["mid_down"])
    return float(tc["mid_range"])


def market_state_score(f: dict, macro_dim: dict) -> float:
    """市场状态得分：均线位置 + 极端恐慌 / 单周暴跌。"""
    ms = CFG["certainty"]["market_state"]
    pv = macro_dim.get("panic_value")
    extreme = CFG["macro"]["panic"]["extreme_threshold"]
    weekly_crash = CFG["certainty"]["weekly_crash"]

    # 极端恐慌：恐慌指标超极端阈值 或 单周暴跌
    if (pv is not None and pv > extreme) or \
       (f.get("ret_5d") is not None and f["ret_5d"] < -weekly_crash):
        return float(ms["panic"])

    above = f.get("above", {})
    above_all = all(above.get(w) for w in (20, 60, 120, 250))
    below_all = f.get("below_all_ma")

    if above_all:
        return float(ms["bull_mid"])
    if above.get(120):
        return float(ms["bull_early"])
    if below_all:
        return float(ms["bear_mid"])
    return float(ms["range"])


def win_rate_score(f: dict, macro_score) -> float:
    """历史胜率代理得分：基准分 + 四项加成，上下限截断。"""
    wr = CFG["certainty"]["win_rate"]
    score = float(wr["base"])
    bonus = wr["bonus"]
    if f.get("price_pct") is not None and f["price_pct"] < 0.20:
        score += float(bonus["valuation_below_20"])
    if f.get("trend") == "up":
        score += float(bonus["tech_up"])
    if f.get("main_inflow") is not None and f["main_inflow"] > 0:
        score += float(bonus["inflow_positive"])
    if macro_score is not None and macro_score > 60:
        score += float(bonus["macro_above_60"])
    return clamp(score, float(wr["floor"]), float(wr["cap"]))


def compute_certainty(f: dict, macro_dim: dict) -> dict:
    """返回确定性系数（0~1）及三个子得分。"""
    w = CFG["certainty"]["weights"]
    tc = trend_consistency_score(f)
    ms = market_state_score(f, macro_dim)
    wr = win_rate_score(f, macro_dim.get("score"))
    factor = (w["trend_consistency"] * tc + w["market_state"] * ms + w["win_rate"] * wr) / 100.0
    return {
        "certainty": round(factor, 3),
        "trend_consistency": round(tc, 1),
        "market_state": round(ms, 1),
        "win_rate": round(wr, 1),
    }
