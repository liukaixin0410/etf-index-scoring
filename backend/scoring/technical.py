# -*- coding: utf-8 -*-
"""技术面评分：均线系统 / 动量排名 / 量价配合 / 波动率回撤，含波动率惩罚。"""
from __future__ import annotations
from typing import Optional

from app.config import CFG
from .common import Indicator, aggregate_dimension, clamp


def _ma_system_score(f: dict) -> float:
    above = f.get("above", {})
    ma = f.get("ma", {})
    above_ratio = sum(1 for w in (20, 60, 120, 250) if above.get(w)) / 4.0
    pairs = [(20, 60), (60, 120), (120, 250)]
    align = sum(1 for a, b in pairs if ma.get(a) and ma.get(b) and ma[a] > ma[b]) / 3.0
    return clamp(above_ratio * 60.0 + align * 40.0)


def _piecewise(value: Optional[float], knots: list[tuple[float, float]],
               default_low: float = 15.0, default_high: float = 90.0) -> Optional[float]:
    """分段线性映射：knots 为 [(阈值, 分数), ...] 按阈值升序。value 越大分数越低时用降序 knots。"""
    if value is None:
        return None
    xs = [k[0] for k in knots]
    ys = [k[1] for k in knots]
    if value <= xs[0]:
        return ys[0]
    if value >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= value <= xs[i + 1]:
            ratio = (value - xs[i]) / (xs[i + 1] - xs[i]) if xs[i + 1] != xs[i] else 0
            return ys[i] + ratio * (ys[i + 1] - ys[i])
    return default_high


def _vol_drawdown_score(f: dict) -> Optional[float]:
    vol = f.get("vol_1y")
    mdd = f.get("mdd_1y")
    # 波动率（年化，越小越好）：阈值用分数（小数）
    vol_score = None
    if vol is not None:
        vol_score = _piecewise(vol, [(0.15, 90), (0.25, 70), (0.35, 50), (0.45, 30), (0.60, 15)])
    dd_score = None
    if mdd is not None:
        dd_score = _piecewise(mdd, [(0.10, 90), (0.20, 70), (0.30, 50), (0.40, 30), (0.55, 15)])
    vals = [s for s in (vol_score, dd_score) if s is not None]
    return sum(vals) / len(vals) if vals else None


def score_technical(f: dict, momentum_score: Optional[float] = None) -> dict:
    """技术面维度。momentum_score 为横截面动量排名分（由 engine 注入）。"""
    w = CFG["technical"]["weights"]

    ma_score = _ma_system_score(f)
    vp_ratio = f.get("volume_price_ratio")
    vp_score = None
    if vp_ratio is not None:
        vp_score = clamp(50.0 + (vp_ratio - 1.0) * 60.0, 10, 95)
    vd_score = _vol_drawdown_score(f)

    indicators = [
        Indicator("ma_system", "均线系统(20/60/120/250)", ma_score, w["ma_system"],
                  raw=f"多头排列={'是' if f.get('bullish_align') else '否'}"),
        Indicator("momentum", "动量排名(20/60/120日)", momentum_score, w["momentum"],
                  raw=f"近20日 {_pct(f.get('ret20'))} / 60日 {_pct(f.get('ret60'))} / 120日 {_pct(f.get('ret120'))}",
                  missing=momentum_score is None),
        Indicator("volume_price", "量价配合", vp_score, w["volume_price"],
                  raw=f"上涨/下跌日均量比={vp_ratio:.2f}" if vp_ratio else "",
                  missing=vp_score is None),
        Indicator("vol_drawdown", "波动率/最大回撤", vd_score, w["volatility_drawdown"],
                  raw=f"年化波动率 {_pct(f.get('vol_1y'))} / 近一年最大回撤 {_pct(f.get('mdd_1y'))}",
                  missing=vd_score is None),
    ]
    dim = aggregate_dimension(indicators)

    # 波动率惩罚（作用于技术面总分）
    vol20 = f.get("vol_20d")
    penalty_mult = 1.0
    if vol20 is not None:
        for rule in sorted(CFG["technical"]["vol_penalty"], key=lambda x: -x["above"]):
            if vol20 > rule["above"]:
                penalty_mult = rule["multiply"]
                break
    if dim["score"] is not None:
        dim["score"] = round(clamp(dim["score"] * penalty_mult), 2)
    dim["vol_penalty_mult"] = penalty_mult
    return dim


def _pct(v):
    return f"{v*100:.1f}%" if isinstance(v, (int, float)) else "NA"
