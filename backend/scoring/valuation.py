# -*- coding: utf-8 -*-
"""估值面评分：五类指数分类型适配，缺失指标权重重分配，周期股 PE 反向解读。"""
from __future__ import annotations

from app.config import CFG
from .common import Indicator, aggregate_dimension, cheapness_score, clamp


def _erp_score(erp):
    """ERP 绝对水平映射（越高=股票相对债券越便宜）。"""
    if erp is None:
        return None
    if erp >= 5.0:
        return 90.0
    if erp >= 4.0:
        return 75.0
    if erp >= 3.0:
        return 60.0
    if erp >= 2.0:
        return 45.0
    return 30.0


def _trend_deviation_score(dev):
    """价格相对长期趋势(250日线)偏离：越低于趋势越便宜。"""
    if dev is None:
        return None
    return clamp(50.0 - dev * 120.0, 10, 95)


def score_valuation(f: dict) -> dict:
    vcfg = CFG["valuation"]
    itype = f.get("type")
    market = f.get("market")
    adapt = vcfg.get("type_adaptation", {}).get(itype, {})
    # 非乐咕官方源（成分合成/官网文件）标注口径，避免与精确历史分位混淆
    approx = "·成分合成" if f.get("val_source") == "synth" else ""

    price_score = cheapness_score(f.get("price_pct"))
    pb_score = cheapness_score(f.get("pb_pct"))
    pe_cheap = cheapness_score(f.get("pe_pct"))
    erp_score = _erp_score(f.get("erp"))
    td_score = _trend_deviation_score(f.get("trend_deviation"))

    indicators = []

    if market in ("港股", "美股", "海外"):
        # 海外型：价格分位 + 趋势偏离 + ERP(海外缺PE→ERP 缺失自动重分配)
        w_price = adapt.get("price_percentile", 0.35)
        w_td = adapt.get("trend_deviation", 0.35)
        w_erp = adapt.get("erp", 0.30)
        indicators.append(Indicator("price_percentile", "价格历史分位", price_score, w_price,
                                    raw=f"价格分位 {_pct100(f.get('price_pct'))}"))
        indicators.append(Indicator("trend_deviation", "趋势偏离度", td_score, w_td,
                                    raw=f"相对250日线 {_signed_pct(f.get('trend_deviation'))}"))
        indicators.append(Indicator("erp", "风险溢价(ERP)", erp_score, w_erp,
                                    raw=f"ERP={f.get('erp'):.2f}%" if f.get('erp') is not None else "",
                                    missing=erp_score is None))
    elif itype == "成长科技型":
        # A股成长：PE 剔除，价格分位上调 + PB + ERP
        indicators.append(Indicator("price_percentile", "价格历史分位", price_score,
                                    adapt.get("price_percentile", 0.60),
                                    raw=f"价格分位 {_pct100(f.get('price_pct'))}"))
        indicators.append(Indicator("pb_percentile", "PB历史分位", pb_score,
                                    adapt.get("pb_percentile", 0.20),
                                    raw=f"PB分位 {_pct100(f.get('pb_pct'))}{approx}",
                                    missing=pb_score is None))
        indicators.append(Indicator("erp", "风险溢价(ERP)", erp_score,
                                    adapt.get("erp", 0.20),
                                    raw=f"ERP={f.get('erp'):.2f}%" if f.get('erp') is not None else "",
                                    missing=erp_score is None))
    else:
        # 宽基价值型 / 周期行业型（A股）
        base = vcfg["base_weights"]
        low_pe_trap = adapt.get("low_pe_trap", False)
        # 周期行业 PB 权重上调
        w_pb = adapt.get("base_pb_weight", base["pb_percentile"])
        w_pe = base["pe_percentile"]
        w_price = base["price_percentile"]
        w_div = base["dividend_percentile"] if itype in vcfg.get("dividend_types", []) else 0.0
        w_erp = base["erp"]

        indicators.append(Indicator("price_percentile", "价格历史分位", price_score, w_price,
                                    raw=f"价格分位 {_pct100(f.get('price_pct'))}"))
        # 周期股 PE 反向解读（低 PE 不给高分）；普通型低 PE = 便宜
        pe_score = (f.get("pe_pct") * 100.0) if (low_pe_trap and f.get("pe_pct") is not None) else pe_cheap
        indicators.append(Indicator("pe_percentile",
                                    "PE历史分位(周期反向)" if low_pe_trap else "PE历史分位",
                                    pe_score, w_pe,
                                    raw=f"PE={f.get('pe'):.1f} 分位 {_pct100(f.get('pe_pct'))}{approx}"
                                    if f.get('pe') is not None else "",
                                    missing=pe_score is None))
        indicators.append(Indicator("pb_percentile", "PB历史分位", pb_score, w_pb,
                                    raw=f"PB={f.get('pb'):.2f} 分位 {_pct100(f.get('pb_pct'))}{approx}"
                                    if f.get('pb') is not None else "",
                                    missing=pb_score is None))
        # 股息率：官方文件每日积累，样本足够后启用分位；此前展示当日值但不计分
        div_pct, div_y = f.get("dividend_pct"), f.get("dividend_yield")
        if div_pct is not None and div_y is not None:
            indicators.append(Indicator("dividend_percentile", "股息率分位",
                                        div_pct * 100.0, w_div,
                                        raw=f"股息率 {div_y:.2f}% 分位 {_pct100(div_pct)}"))
        elif div_y is not None:
            indicators.append(Indicator("dividend_percentile", "股息率分位", None, w_div,
                                        raw=f"股息率 {div_y:.2f}%（分位积累中）", missing=True))
        else:
            indicators.append(Indicator("dividend_percentile", "股息率分位", None, w_div,
                                        raw="股息率·数据源未接入", missing=True))
        indicators.append(Indicator("erp", "股债风险溢价(ERP)", erp_score, w_erp,
                                    raw=f"ERP={f.get('erp'):.2f}%" if f.get('erp') is not None else "",
                                    missing=erp_score is None))

    return aggregate_dimension(indicators)


def _pct100(v):
    return f"{v*100:.0f}%" if isinstance(v, (int, float)) else "NA"


def _signed_pct(v):
    if not isinstance(v, (int, float)):
        return "NA"
    return f"{v*100:+.1f}%"
