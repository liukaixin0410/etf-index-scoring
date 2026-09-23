# -*- coding: utf-8 -*-
"""横向全市场竞争力分：四项同市场 Percentile Rank 算术平均 + 安全门槛。"""
from __future__ import annotations

from app.config import CFG
from .common import cross_rank_score, clamp, Indicator, aggregate_dimension


def _cheapness_raw(f: dict) -> float | None:
    """估值吸引力原始值：价格分位越低越便宜（三市场通用，跨类型可比）。"""
    p = f.get("price_pct")
    return (1.0 - p) if p is not None else None


def compute_horizontal(features: list[dict]) -> dict:
    """对全部指数按同市场分组做 Percentile Rank，返回 {code: dimension_dict}。"""
    w = CFG["horizontal"]["weights"]
    bench_cfg = CFG["horizontal"]["benchmark"]

    # 市场基准动量（超额动量 = 指数动量 - 同市场基准动量）
    by_code = {f["code"]: f for f in features}
    bench_momentum = {}
    for mkt, bench_code in bench_cfg.items():
        if bench_code in by_code:
            bench_momentum[mkt] = by_code[bench_code].get("momentum_raw")

    # 按市场分组
    markets = {}
    for f in features:
        markets.setdefault(f["market"], []).append(f)

    results = {}
    for mkt, peers in markets.items():
        codes = [p["code"] for p in peers]
        cheap_vals = {c: _cheapness_raw(by_code[c]) for c in codes}
        # 超额动量
        excess = {}
        for c in codes:
            mom = by_code[c].get("momentum_raw")
            bench = bench_momentum.get(mkt)
            if mom is not None and bench is not None:
                excess[c] = mom - bench
            else:
                excess[c] = mom
        inflow_vals = {c: by_code[c].get("inflow_ratio") for c in codes}
        rar_vals = {c: by_code[c].get("risk_adj_return") for c in codes}

        peer_cheap = [cheap_vals[c] for c in codes]
        peer_excess = [excess[c] for c in codes]
        peer_inflow = [inflow_vals[c] for c in codes]
        peer_rar = [rar_vals[c] for c in codes]

        for c in codes:
            f = by_code[c]
            inds = [
                Indicator("valuation_rank", "估值吸引力排名",
                          cross_rank_score(cheap_vals[c], peer_cheap, higher_is_better=True),
                          w["valuation_rank"],
                          raw=f"价格分位 {f.get('price_pct')*100:.0f}%" if f.get('price_pct') is not None else ""),
                Indicator("excess_momentum_rank", "超额动量排名",
                          cross_rank_score(excess[c], peer_excess, higher_is_better=True),
                          w["excess_momentum_rank"],
                          raw=f"超额动量 {excess[c]*100:+.1f}%" if excess.get(c) is not None else ""),
                Indicator("fund_inflow_rank", "资金净流入强度",
                          cross_rank_score(inflow_vals[c], peer_inflow, higher_is_better=True),
                          w["fund_inflow_rank"],
                          raw=f"净流入/规模 {f.get('inflow_ratio')*100:+.2f}%" if f.get('inflow_ratio') is not None else ""),
                Indicator("risk_adj_return_rank", "风险调整收益",
                          cross_rank_score(rar_vals[c], peer_rar, higher_is_better=True),
                          w["risk_adj_return_rank"],
                          raw=f"收益/波动 {f.get('risk_adj_return'):.2f}" if f.get('risk_adj_return') is not None else ""),
            ]
            dim = aggregate_dimension(inds)
            dim = _apply_safety_gate(f, dim)
            results[c] = dim
    return results


def _apply_safety_gate(f: dict, dim: dict) -> dict:
    """安全门槛：20/60/120 均线之下 ×0.7；近20日回撤>15% ×0.85（可叠加）。"""
    gate = CFG["horizontal"]["safety_gate"]
    mult = 1.0
    gates = []
    if f.get("below_all_ma"):
        mult *= gate["below_all_ma_multiply"]
        gates.append(f"均线之下×{gate['below_all_ma_multiply']}")
    dd20 = f.get("dd_20d")
    if dd20 is not None and dd20 > gate["drawdown_20d_above"]:
        mult *= gate["drawdown_multiply"]
        gates.append(f"回撤>15%×{gate['drawdown_multiply']}")
    if dim["score"] is not None:
        dim["score"] = round(clamp(dim["score"] * mult), 2)
    dim["gate_mult"] = mult
    dim["gate_note"] = "；".join(gates) if gates else "无"
    return dim
