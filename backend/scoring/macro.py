# -*- coding: utf-8 -*-
"""宏观适配性评分：A股股债溢价 / 海外汇率与美债利率 + 恐慌指标(VIX)分类调整。"""
from __future__ import annotations

from app.config import CFG
from .common import Indicator, aggregate_dimension, clamp


def _erp_macro_score(erp):
    if erp is None:
        return None
    if erp >= 5:
        return 85.0
    if erp >= 4:
        return 72.0
    if erp >= 3:
        return 58.0
    if erp >= 2:
        return 42.0
    return 28.0


def _us_yield_score(y):
    """美债10年利率：越低对权益越友好。"""
    if y is None:
        return None
    if y < 3.5:
        return 85.0
    if y < 4.0:
        return 70.0
    if y < 4.5:
        return 55.0
    if y < 5.0:
        return 40.0
    return 25.0


def panic_value(f: dict, macro: dict):
    """返回该指数对应市场的恐慌指标值：A股 QVIX；港股恒生年化波动率；美股/海外标普年化波动率。"""
    market = f.get("market")
    if market == "A股":
        return macro.get("qvix")
    if market == "港股":
        return macro.get("hk_vol_20d")
    if market in ("美股", "海外"):
        return macro.get("us_vol_20d")
    return None


def score_macro(f: dict, macro: dict) -> dict:
    cfg = CFG["macro"]
    w = cfg["weights"]
    market = f.get("market")
    indicators = []

    if market == "A股":
        erp_score = _erp_macro_score(f.get("erp"))
        indicators.append(Indicator("cn_erp_change", "A股股债风险溢价", erp_score,
                                    w["cn_erp_change"],
                                    raw=f"ERP={f.get('erp'):.2f}%" if f.get('erp') is not None else "",
                                    missing=erp_score is None))
    else:
        # 海外：汇率趋势 + 美债利率
        fx_fresh = macro.get("fx_fresh", False)
        fx_val = macro.get("fx_usd_cny")
        fx_score = None  # 汇率趋势需历史；免费源停更 → 缺失重分配
        indicators.append(Indicator("fx_trend", "汇率趋势(美元/人民币)", fx_score, w["fx_trend"],
                                    raw=(f"中间价 {fx_val:.1f}" if fx_val else "") +
                                        ("" if fx_fresh else "（数据停更）"),
                                    missing=True))
        y_score = _us_yield_score(macro.get("us_10y"))
        indicators.append(Indicator("us_yield", "美债10年利率", y_score, w["us_yield"],
                                    raw=f"美债10Y {macro.get('us_10y')}%",
                                    missing=y_score is None))

    dim = aggregate_dimension(indicators)

    # ---- 恐慌指标分类调整 ----
    pv = panic_value(f, macro)
    threshold = cfg["panic"]["threshold"]
    mult = cfg["panic"]["multiply"]
    factor = 1.0
    panicked = False
    if pv is not None and pv > threshold:
        panicked = True
        asset = f.get("asset_class", "risk")
        if asset == "defensive":
            factor = mult["defensive"]
        elif asset == "neutral":
            factor = mult["neutral"]
        else:
            factor = mult["risk"]
    if dim["score"] is not None:
        dim["score"] = round(clamp(dim["score"] * factor), 2)
    dim["panic_value"] = pv
    dim["panicked"] = panicked
    dim["panic_mult"] = factor
    return dim
