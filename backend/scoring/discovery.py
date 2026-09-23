# -*- coding: utf-8 -*-
"""第零层：指数候选池自动发现 / 淘汰规则（纯函数，可单测；M6 由定时任务编排调用）。

资金流驱动发现采用"三重验证"：份额增长 + 绝对净流入 + 相对规模占比 必须同时满足，
避免"2000亿规模、5000万流入"这类绝对额达标但相对占比极低的误触发。
"""
from __future__ import annotations

from app.config import CFG


def passes_pool_gate(scale_yi: float | None, list_days: int | None,
                     turnover_wan: float | None) -> dict:
    """ETF 原始池基础门槛：规模≥1亿、上市≥90天、日均成交额≥500万。"""
    g = CFG["discovery"]["pool_gate"]
    checks = {
        "scale": scale_yi is not None and scale_yi >= g["min_scale_yi"],
        "list_days": list_days is not None and list_days >= g["min_list_days"],
        "turnover": turnover_wan is not None and turnover_wan >= g["min_turnover_wan"],
    }
    return {"pass": all(checks.values()), "checks": checks}


def fund_flow_trigger(scale_yi: float | None,
                      share_growth_20d: float | None,
                      net_inflow_20d_wan: float | None,
                      consecutive_pos_days: int,
                      consecutive_inflow_wan: float | None,
                      single_day_share_growth: float | None = None,
                      single_day_inflow_wan: float | None = None) -> dict:
    """资金流驱动发现（三重验证，需同时满足；单日暴增为替代触发）。

    规模单位：亿元；金额单位：万元。占比 = 净流入(万) / 规模(万)。
    """
    cfg = CFG["discovery"]["fund_flow_trigger"]
    scale_wan = (scale_yi or 0.0) * 10000.0  # 1亿 = 10000万

    # ① 近20日份额增长率 > 20%
    cond_growth = share_growth_20d is not None and share_growth_20d > cfg["share_growth_20d"]
    # ② 近20日累计净流入绝对额 ≥ 5000万
    cond_abs = (net_inflow_20d_wan is not None
                and net_inflow_20d_wan >= cfg["net_inflow_20d_wan"])
    # ③ 近5日连续净流入：连续为正 + 累计≥5000万 + 占规模比 > 3%
    ratio_5d = 0.0
    if scale_wan > 0 and consecutive_inflow_wan:
        ratio_5d = consecutive_inflow_wan / scale_wan
    cond_5d = (
        consecutive_pos_days >= cfg["consecutive_days"]
        and (consecutive_inflow_wan or 0.0) >= cfg["consecutive_inflow_wan"]
        and ratio_5d > cfg["consecutive_ratio"]
    )
    triple = bool(cond_growth and cond_abs and cond_5d)

    # 替代触发：单日份额暴增 > 10% 且 单日净流入 > 2000万
    spike = False
    if single_day_share_growth is not None and single_day_inflow_wan is not None:
        spike = (single_day_share_growth > cfg["single_day_share_jump"]
                 and single_day_inflow_wan > cfg["single_day_inflow_wan"])

    return {
        "trigger": triple or spike,
        "triple_verified": triple,
        "single_day_spike": spike,
        "checks": {
            "share_growth_20d": cond_growth,
            "net_inflow_abs_5000w": cond_abs,
            "consecutive_5d": cond_5d,
            "inflow_ratio_5d": round(ratio_5d, 6),
        },
    }


def valuation_trigger(pe_pb_percentile: float | None = None,
                      dividend_percentile: float | None = None) -> dict:
    """估值异动发现：PE/PB 分位 < 20%（估值洼地）或 股息率分位 > 80%（高股息）。"""
    cfg = CFG["discovery"]["valuation_trigger"]
    cheap = pe_pb_percentile is not None and pe_pb_percentile < cfg["pe_pb_percentile_below"]
    high_div = (dividend_percentile is not None
                and dividend_percentile > cfg["dividend_percentile_above"])
    tags = []
    if cheap:
        tags.append("估值洼地")
    if high_div:
        tags.append("高股息")
    return {"trigger": cheap or high_div, "tags": tags}
