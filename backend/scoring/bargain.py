# -*- coding: utf-8 -*-
"""买入时机分（独立逆向指标）：估值安全边际 40% + 超跌程度 30% + 抄底资金 30%。"""
from __future__ import annotations

from app.config import CFG
from .common import clamp, cheapness_score, Indicator, aggregate_dimension


def _safety_margin(f: dict):
    """估值安全边际：价格分位 + PE 分位越低位越安全。"""
    price_s = cheapness_score(f.get("price_pct"))
    pe_s = cheapness_score(f.get("pe_pct"))
    vals = [s for s in (price_s, pe_s) if s is not None]
    return sum(vals) / len(vals) if vals else None


def _oversold_score(f: dict):
    """超跌程度（逆向）：中期跌幅越大、越超跌，买入时机分越高。"""
    r = f.get("ret120")
    if r is None:
        r = f.get("ret60")
    if r is None:
        return None
    # 跌幅映射：-30%→95，-20%→80，-10%→65，0→45，+10%→30，+20%→15
    return clamp(45.0 - r * 150.0, 10, 95)


def _bottom_capital_score(f: dict):
    """抄底资金：价格下跌但资金净流入/份额增长 = 底部资金信号。"""
    ret20 = f.get("ret20")
    inflow = f.get("main_inflow")
    share_up = (f.get("share_growth") or 0) > 0.05
    price_down = ret20 is not None and ret20 < 0
    if inflow is None and not share_up:
        return None
    inflow_pos = inflow is not None and inflow > 0
    if price_down and (inflow_pos or share_up):
        return 90.0
    if inflow_pos or share_up:
        return 68.0
    if price_down:
        return 45.0
    return 32.0


def score_bargain(f: dict) -> dict:
    w = CFG["bargain"]["weights"]
    inds = [
        Indicator("safety_margin", "估值安全边际", _safety_margin(f), w["safety_margin"],
                  raw=f"价格分位 {f.get('price_pct')*100:.0f}%" if f.get('price_pct') is not None else ""),
        Indicator("oversold", "超跌程度", _oversold_score(f), w["oversold"],
                  raw=f"近120日 {f.get('ret120')*100:+.1f}%" if f.get('ret120') is not None else ""),
        Indicator("bottom_capital", "抄底资金", _bottom_capital_score(f), w["bottom_capital"],
                  raw=f"主力净流入 {f.get('main_inflow')/1e8:+.2f}亿" if f.get('main_inflow') is not None else ""),
    ]
    dim = aggregate_dimension(inds)
    grade = None
    if dim["score"] is not None:
        for g in CFG["bargain"]["grades"]:
            if dim["score"] >= g["min"]:
                grade = g["label"]
                break
    dim["grade"] = grade
    # 三个子因子分（前端进度条）
    sub = {i["indicator"]: i["sub_score"] for i in dim["indicators"]}
    dim["safety"] = sub.get("safety_margin")
    dim["oversold"] = sub.get("oversold")
    dim["capital"] = sub.get("bottom_capital")
    return dim
