# -*- coding: utf-8 -*-
"""指数底层健康度：仅 A 股执行；亏损占比>30% 或 PE 覆盖率<60% 触发惩罚。

免费源暂无成分股逐只盈亏/PE，生产环境数据不足时不误罚（status="数据不足"）；
规则完整实现，可由接入逐只财务数据或单测直接驱动。
"""
from __future__ import annotations

from app.config import CFG


def check_health(market: str, loss_ratio: float | None = None,
                 pe_coverage: float | None = None) -> dict:
    hcfg = CFG["health"]
    if market not in hcfg.get("enabled_markets", []):
        return {
            "penalty": False, "status": "不适用",
            "loss_trigger": False, "coverage_trigger": False, "both_triggered": False,
            "note": "港股/美股/跨境不适用",
        }

    if loss_ratio is None and pe_coverage is None:
        return {
            "penalty": False, "status": "数据不足",
            "loss_trigger": False, "coverage_trigger": False, "both_triggered": False,
            "note": "成分股逐只盈亏/PE 数据未接入，暂不扣分",
        }

    loss_trig = loss_ratio is not None and loss_ratio > hcfg["loss_ratio_threshold"]
    cov_trig = pe_coverage is not None and pe_coverage < hcfg["pe_coverage_threshold"]
    both = loss_trig and cov_trig
    penalty = loss_trig or cov_trig
    status = "失效" if both else ("减弱" if penalty else "正常")
    return {
        "penalty": penalty, "status": status,
        "loss_trigger": loss_trig, "coverage_trigger": cov_trig,
        "both_triggered": both, "penalty_score": hcfg["penalty_score"],
        "note": "；".join(x for x in [
            f"亏损占比 {loss_ratio*100:.0f}%" if loss_trig else "",
            f"PE覆盖率 {pe_coverage*100:.0f}%" if cov_trig else "",
        ] if x) or "正常",
    }
