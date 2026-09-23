# -*- coding: utf-8 -*-
"""资金面评分：ETF 份额变化(×价格方向) / 成交额趋势 / 融资余额。

份额快照需自建积累 20 个交易日；不足或海外无份额时，按配置权重转给成交额与主力资金。
"""
from __future__ import annotations

from app.config import CFG
from .common import Indicator, aggregate_dimension, clamp


def _turnover_trend_score(ratio):
    if ratio is None:
        return None
    return clamp(55.0 + (ratio - 1.0) * 70.0, 20, 95)


def _inflow_score(inflow):
    """主力净流入（元）：正且规模大→高分。"""
    if inflow is None:
        return None
    yi = inflow / 1e8  # 亿元
    if yi >= 5:
        return 92.0
    if yi >= 1:
        return 80.0
    if yi >= 0:
        return 68.0
    if yi >= -1:
        return 42.0
    if yi >= -5:
        return 30.0
    return 18.0


def _share_change_score(f):
    """份额变化 × 价格方向 → 份额价格矩阵。"""
    growth = f.get("share_growth")
    if growth is None:
        return None
    price_up = (f.get("ret20") or 0) > 0
    share_up = growth > 0.0
    m = CFG["fund_flow"]["share_price_matrix"]
    if (not price_up) and share_up:
        return float(m["price_down_share_up"])
    if price_up and share_up:
        return float(m["price_up_share_up"])
    if (not price_up) and (not share_up):
        return float(m["price_down_share_down"])
    return float(m["price_up_share_down"])


def score_fund_flow(f: dict) -> dict:
    cfg = CFG["fund_flow"]
    w = cfg["weights"]
    market = f.get("market")
    is_overseas = market in ("港股", "美股", "海外")

    turnover_score = _turnover_trend_score(f.get("turnover_trend"))
    inflow_score = _inflow_score(f.get("main_inflow"))

    indicators = []
    share_ready = bool(f.get("share_available")) and not is_overseas

    if share_ready:
        # A股且份额快照积累足够：份额变化 50% + 成交额趋势 30% + 融资余额 20%(未接入→重分配)
        share_score = _share_change_score(f)
        indicators.append(Indicator("share_change", "ETF份额变化(×价格方向)", share_score,
                                    w["share_change"],
                                    raw=f"份额20日变化 {f.get('share_growth')*100:+.1f}%"
                                    if f.get('share_growth') is not None else "",
                                    missing=share_score is None))
        indicators.append(Indicator("turnover_trend", "成交额趋势", turnover_score,
                                    w["turnover_trend"],
                                    raw=f"20日/年均量比 {f.get('turnover_trend'):.2f}"
                                    if f.get('turnover_trend') is not None else "",
                                    missing=turnover_score is None))
        if market in cfg.get("margin_enabled_markets", []):
            indicators.append(Indicator("margin_balance", "融资余额占比", None,
                                        w["margin_balance"],
                                        raw="融资余额·数据源未接入", missing=True))
    else:
        # 上线初期 / 海外：份额权重转给成交额趋势 + 主力资金
        fb = cfg["overseas_redirect"] if is_overseas else cfg["bootstrap_fallback"]
        note = "海外无份额历史" if is_overseas else "份额快照积累中(<20日)"
        indicators.append(Indicator("turnover_trend", f"成交额趋势({note})", turnover_score,
                                    fb["turnover_trend"],
                                    raw=f"20日/年均量比 {f.get('turnover_trend'):.2f}"
                                    if f.get('turnover_trend') is not None else "",
                                    missing=turnover_score is None))
        indicators.append(Indicator("main_inflow", "主力资金净流入", inflow_score,
                                    fb["main_inflow"],
                                    raw=f"主力净流入 {f.get('main_inflow')/1e8:+.2f}亿"
                                    if f.get('main_inflow') is not None else "",
                                    missing=inflow_score is None))

    return aggregate_dimension(indicators)
