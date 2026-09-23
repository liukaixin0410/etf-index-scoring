# -*- coding: utf-8 -*-
"""评分引擎公共工具：截断、缺数据权重重分配、分位数、等级映射、计算链结构。"""
from __future__ import annotations
from typing import Optional, Sequence

from app.config import CFG


def clamp(x: Optional[float], lo: float = 0.0, hi: float = 100.0) -> Optional[float]:
    if x is None:
        return None
    return max(lo, min(hi, x))


def hist_percentile(current: Optional[float], history: Sequence[float]) -> Optional[float]:
    """历史分位：history 中 <= current 的比例（0~1）。current/history 为空返回 None。"""
    if current is None:
        return None
    vals = [v for v in history if v is not None]
    if not vals:
        return None
    below = sum(1 for v in vals if v <= current)
    return below / len(vals)


def cross_rank_score(value: Optional[float], peers: Sequence[Optional[float]],
                     higher_is_better: bool = True) -> Optional[float]:
    """横截面 Percentile Rank → 0~100 分。

    分位 = (排名 / 总数) × 100；higher_is_better=False 时取反（值越小越好）。
    """
    if value is None:
        return None
    vals = [v for v in peers if v is not None]
    if not vals:
        return None
    n = len(vals)
    if higher_is_better:
        better = sum(1 for v in vals if v <= value)   # 值越大排名越前
    else:
        better = sum(1 for v in vals if v >= value)   # 值越小排名越前
    pct = better / n
    return clamp(pct * 100.0)


def cheapness_score(percentile: Optional[float]) -> Optional[float]:
    """估值分位 → 便宜程度分：分位越低越便宜，得分越高。"""
    if percentile is None:
        return None
    return clamp((1.0 - percentile) * 100.0)


class Indicator:
    """单个子指标：原始值 + 单项分 + 配置权重 + 是否缺失。"""

    def __init__(self, key: str, label: str, sub_score: Optional[float],
                 weight: float, raw: str = "", missing: bool = False):
        self.key = key
        self.label = label
        self.sub_score = clamp(sub_score)
        self.weight = float(weight)
        self.raw = raw
        self.missing = missing or sub_score is None

    def to_dict(self, norm_weight: float) -> dict:
        contribution = None
        if self.sub_score is not None:
            contribution = round(self.sub_score * norm_weight, 4)
        return {
            "indicator": self.key,
            "label": self.label,
            "raw_value": self.raw,
            "sub_score": None if self.sub_score is None else round(self.sub_score, 2),
            "weight": round(norm_weight, 4),
            "contribution": None if contribution is None else round(contribution, 2),
            "missing": self.missing,
        }


def aggregate_dimension(indicators: Sequence[Indicator]) -> dict:
    """把一个维度的子指标聚合成维度分。

    缺数据不凑分：缺失指标权重按比例重分配给有效指标；全部缺失返回 None。
    返回 {score, missing_count, indicators: [计算链...]}。
    """
    valid = [ind for ind in indicators if not ind.missing and ind.sub_score is not None]
    total_w = sum(ind.weight for ind in valid)
    out_inds = []
    if total_w <= 0:
        for ind in indicators:
            d = ind.to_dict(0.0)
            d["weight"] = round(ind.weight, 4)
            out_inds.append(d)
        return {"score": None, "missing_count": len(indicators), "indicators": out_inds}

    score = 0.0
    for ind in indicators:
        if ind in valid:
            norm_w = ind.weight / total_w
            score += ind.sub_score * norm_w
            out_inds.append(ind.to_dict(norm_w))
        else:
            d = ind.to_dict(0.0)
            d["weight"] = 0.0
            out_inds.append(d)
    return {
        "score": round(clamp(score), 2),
        "missing_count": len(indicators) - len(valid),
        "indicators": out_inds,
    }


def grade_label(score: Optional[float]) -> Optional[str]:
    """按 config.grades 映射等级标签。"""
    if score is None:
        return None
    for g in CFG["grades"]:
        if score >= g["min"]:
            return g["label"]
    return CFG["grades"][-1]["label"]


def confidence_label(missing_count: int) -> tuple[str, str]:
    """按缺失子指标数返回 (置信度 key, 展示文本)。"""
    conf = CFG["confidence"]
    if missing_count <= conf["high"]["missing_max"]:
        return "high", f'{conf["high"]["mark"]} {conf["high"]["label"]}'
    if missing_count <= conf["mid"]["missing_max"]:
        return "mid", f'{conf["mid"]["mark"]} {conf["mid"]["label"]}'
    return "low", f'{conf["low"]["mark"]} {conf["low"]["label"]}'
