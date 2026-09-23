# -*- coding: utf-8 -*-
"""四象限策略分型 + 估值-动量信号 + 健康度锁定联动。"""
from __future__ import annotations

from app.config import CFG


def assign_quadrant(score: float, certainty: float) -> dict:
    """综合分 + 确定性系数 → 四象限。返回 {key,name,position,color}。"""
    sc = CFG["strategy"]
    q = sc["quadrants"]
    s_th = sc["score_threshold"]
    c_th = sc["certainty_threshold"]
    if score is None:
        key = "double_avoid"
    elif score >= s_th and certainty >= c_th:
        key = "right_attack"
    elif score >= s_th and certainty < c_th:
        key = "left_layout"
    elif score < s_th and certainty >= c_th:
        key = "trend_spec"
    else:
        key = "double_avoid"
    conf = q[key]
    return {
        "key": key, "name": conf["name"], "position": conf["position"],
        "color": conf.get("color", "#888"),
    }


def apply_health_lock(quadrant: dict, health: dict) -> dict:
    """健康度惩罚：强制锁定下半区，仓位上限 20%；两项同时触发→双重回避/0%。"""
    if not health.get("penalty"):
        return quadrant
    hcfg = CFG["health"]
    if health.get("both_triggered"):
        conf = CFG["strategy"]["quadrants"]["double_avoid"]
        return {"key": "double_avoid", "name": hcfg["both_trigger_quadrant"],
                "position": "0%", "color": conf.get("color", "#DC2626"),
                "health_locked": True}
    # 单项触发：若在上半区则压到"趋势投机"，仓位上限 20%
    if quadrant["key"] in ("right_attack", "left_layout"):
        conf = CFG["strategy"]["quadrants"]["trend_spec"]
        return {"key": "trend_spec", "name": conf["name"],
                "position": "≤20%", "color": conf.get("color", "#F97316"),
                "health_locked": True}
    return {**quadrant, "position": "≤20%", "health_locked": True}


def valuation_momentum_signal(f: dict) -> dict:
    """估值-动量四象限提示：低估值+强动量=黄金窗口 等。"""
    sig = CFG["strategy"]["signals"]
    cheap = f.get("price_pct") is not None and f["price_pct"] < 0.30
    expensive = f.get("price_pct") is not None and f["price_pct"] > 0.70
    strong_momentum = f.get("trend") == "up" or (f.get("momentum_raw") or 0) > 0.05

    if cheap and strong_momentum:
        s = sig["golden_window"]
        return {"name": s["name"], "desc": s.get("desc", ""), "color": s["color_start"]}
    if cheap and not strong_momentum:
        s = sig["left_chance"]
        return {"name": s["name"], "color": s["color"]}
    if expensive and strong_momentum:
        s = sig["trend_chase"]
        return {"name": s["name"], "color": s["color"]}
    if expensive and not strong_momentum:
        s = sig["double_warn"]
        return {"name": s["name"], "color": s["color"]}
    return {"name": "均衡区", "color": "#94A3B8"}
