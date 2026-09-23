# -*- coding: utf-8 -*-
"""特征工程：从原始表加载并计算评分所需的每个指数/基金特征（纯 pandas，可单测）。"""
from __future__ import annotations
from typing import Optional

import numpy as np
import pandas as pd

from app.config import CFG
from .common import hist_percentile

TRADING_DAYS = 252


def load_bars_df(session, index_code: str) -> pd.DataFrame:
    from app import models as M
    rows = session.query(M.IndexDailyBar).filter_by(index_code=index_code)\
        .order_by(M.IndexDailyBar.trade_date).all()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame({
        "date": [r.trade_date for r in rows],
        "open": [float(r.open) if r.open is not None else np.nan for r in rows],
        "high": [float(r.high) if r.high is not None else np.nan for r in rows],
        "low": [float(r.low) if r.low is not None else np.nan for r in rows],
        "close": [float(r.close) if r.close is not None else np.nan for r in rows],
        "volume": [float(r.volume) if r.volume is not None else np.nan for r in rows],
    })
    return df.dropna(subset=["close"]).reset_index(drop=True)


def load_valuation_df(session, index_code: str) -> pd.DataFrame:
    from app import models as M
    rows = session.query(M.IndexValuationBar).filter_by(index_code=index_code)\
        .order_by(M.IndexValuationBar.trade_date).all()
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame({
        "date": [r.trade_date for r in rows],
        "pe": [float(r.pe) if r.pe is not None else np.nan for r in rows],
        "pb": [float(r.pb) if r.pb is not None else np.nan for r in rows],
        "dividend_yield": [float(r.dividend_yield) if r.dividend_yield is not None
                           else np.nan for r in rows],
        "source": [r.source for r in rows],
    })


def load_etf_history(session, index_code: str) -> pd.DataFrame:
    """该指数关联 ETF 的快照历史（按日期聚合），用于份额变化/资金流。"""
    from app import models as M
    rows = session.query(M.EtfSpotSnapshot).join(
        M.EtfInfo, M.EtfInfo.etf_code == M.EtfSpotSnapshot.etf_code
    ).filter(M.EtfInfo.index_code == index_code).order_by(
        M.EtfSpotSnapshot.snapshot_date).all()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame({
        "date": [r.snapshot_date for r in rows],
        "etf_code": [r.etf_code for r in rows],
        "shares": [float(r.shares) if r.shares is not None else np.nan for r in rows],
        "turnover": [float(r.turnover) if r.turnover is not None else np.nan for r in rows],
        "inflow": [float(r.main_net_inflow) if r.main_net_inflow is not None else np.nan for r in rows],
        "total_mv": [float(r.total_mv) if r.total_mv is not None else np.nan for r in rows],
        "premium": [float(r.premium) if r.premium is not None else np.nan for r in rows],
    })
    return df


def _max_drawdown(close: pd.Series) -> float:
    """近一年最大回撤（正数，0~1）。"""
    c = close.dropna()
    if len(c) < 5:
        return 0.0
    roll_max = c.cummax()
    dd = (c / roll_max - 1.0)
    return float(-dd.min())


def compute_index_features(item: dict, bars: pd.DataFrame, val: pd.DataFrame,
                           etf_hist: pd.DataFrame, macro: dict) -> Optional[dict]:
    """计算单个指数的全部原始特征，返回 dict；数据不足返回 None。"""
    if bars is None or bars.empty or len(bars) < 60:
        return None

    close = bars["close"].astype(float)
    volume = bars["volume"].astype(float)
    last_close = float(close.iloc[-1])

    # ---- 均线 ----
    ma_windows = CFG["technical"]["ma_windows"]
    mas = {}
    above = {}
    for w in ma_windows:
        if len(close) >= w:
            ma = float(close.rolling(w).mean().iloc[-1])
            mas[w] = ma
            above[w] = last_close > ma
        else:
            mas[w] = None
            above[w] = False
    ma20, ma60, ma120, ma250 = mas.get(20), mas.get(60), mas.get(120), mas.get(250)
    below_all_ma = all((not above.get(w, False)) for w in (20, 60, 120))
    bullish_align = bool(
        ma20 and ma60 and ma120 and ma250
        and ma20 > ma60 > ma120 > ma250
    )

    # ---- 趋势状态 ----
    if above.get(120, False) and (ma20 and ma60 and ma20 > ma60):
        trend = "up"
    elif (not above.get(120, True)) and ma20 and ma60 and ma20 < ma60:
        trend = "down"
    else:
        trend = "range"

    # ---- 动量（收益率）----
    def ret(n):
        if len(close) > n:
            return float(close.iloc[-1] / close.iloc[-1 - n] - 1.0)
        return None
    ret20, ret60, ret120, ret_1y = ret(20), ret(60), ret(120), ret(TRADING_DAYS)
    ret_5d = ret(5)
    momentum_raw = np.mean([r for r in (ret20, ret60, ret120) if r is not None]) if any(
        r is not None for r in (ret20, ret60, ret120)) else None

    # ---- 波动率 / 回撤 ----
    rets = close.pct_change().dropna()
    vol_20d = float(rets.tail(20).std() * np.sqrt(TRADING_DAYS)) if len(rets) >= 20 else None
    vol_1y = float(rets.tail(TRADING_DAYS).std() * np.sqrt(TRADING_DAYS)) if len(rets) >= 60 else vol_20d
    mdd_1y = _max_drawdown(close.tail(TRADING_DAYS))
    dd_20d = _max_drawdown(close.tail(21))
    risk_adj_return = float(ret_1y / vol_1y) if (ret_1y is not None and vol_1y) else None

    # ---- 量价配合（近20日：上涨日均量 vs 下跌日均量）----
    vp = None
    if len(bars) >= 21:
        chg = close.diff().tail(20)
        vol20 = volume.tail(20)
        up_vol = vol20[chg > 0].mean()
        dn_vol = vol20[chg < 0].mean()
        if dn_vol and dn_vol > 0:
            ratio = float(up_vol / dn_vol) if up_vol and not pd.isna(up_vol) else 1.0
            vp = ratio
    # 成交额趋势：近20日均量 / 近一年均量
    turnover_trend = None
    if len(volume) >= TRADING_DAYS:
        recent = volume.tail(20).mean()
        base = volume.tail(TRADING_DAYS).mean()
        if base and base > 0:
            turnover_trend = float(recent / base)

    # ---- 价格历史分位（窗口 10 年，降级 5/3 年）----
    hist_years = CFG["valuation"].get("history_years", 10)
    hist_win = min(len(close), hist_years * TRADING_DAYS)
    if hist_win < 250 and len(close) >= 250:
        hist_win = 250
    price_pct = hist_percentile(last_close, close.tail(hist_win).tolist())
    # 价格相对 250 日趋势偏离（海外估值用）
    trend_deviation = None
    if ma250:
        trend_deviation = float(last_close / ma250 - 1.0)

    # ---- PE / PB / 股息率 分位（窗口 history_years；合成序列仅近一年）----
    pe_pct = pb_pct = pe_value = pb_value = None
    div_value = div_pct = val_source = None
    if val is not None and not val.empty:
        hist_years_v = CFG["valuation"].get("history_years", 10)
        cutoff = pd.Timestamp(val["date"].max()) - pd.Timedelta(days=365 * hist_years_v)
        win = val[pd.to_datetime(val["date"]) >= cutoff]

        def _latest_pct(col: str, min_samples: int):
            sub = win.dropna(subset=[col])
            if sub.empty:
                return None, None, None
            last = sub.iloc[-1]
            value = float(last[col])
            samples = sub[col].astype(float).tolist()
            pct = hist_percentile(value, samples) if len(samples) >= min_samples else None
            return value, pct, last.get("source")

        pe_value, pe_pct, pe_src = _latest_pct("pe", 30)
        pb_value, pb_pct, pb_src = _latest_pct("pb", 30)
        div_value, div_pct, _ = _latest_pct("dividend_yield", 60)
        # 窗口内含成分合成行才标近似口径；纯官方序列（乐咕/官网叠加）不标
        win_src = set(win["source"].dropna().tolist()) if "source" in win.columns else set()
        val_source = "synth" if "synth" in win_src else (pe_src or pb_src)

    # ---- ERP（A股：盈利收益率 - 10年国债）----
    erp = None
    cn_10y = macro.get("cn_10y")
    if pe_value and cn_10y is not None and pe_value > 0:
        earnings_yield = 100.0 / pe_value
        erp = earnings_yield - float(cn_10y)

    # ---- 资金流（聚合关联 ETF）----
    share_growth = main_inflow = etf_total_mv = None
    share_available = False
    if etf_hist is not None and not etf_hist.empty:
        snap_dates = sorted(etf_hist["date"].unique())
        last_day = etf_hist[etf_hist["date"] == snap_dates[-1]]
        main_inflow = float(last_day["inflow"].sum())
        etf_total_mv = float(last_day["total_mv"].sum())
        # 份额变化：最新一日总份额 vs 20 交易日前（快照积累足够才启用）
        if len(snap_dates) >= CFG["fund_flow"].get("share_snapshot_days", 20):
            share_available = True
            latest = last_day["shares"].sum()
            past = etf_hist[etf_hist["date"] == snap_dates[-20]]["shares"].sum()
            if past and past > 0:
                share_growth = float(latest / past - 1.0)

    return {
        "code": item["code"], "name": item["name"], "market": item["market"],
        "type": item["type"], "asset_class": item.get("asset_class", "risk"),
        "last_close": last_close,
        "ma": {20: ma20, 60: ma60, 120: ma120, 250: ma250},
        "above": above, "below_all_ma": below_all_ma, "bullish_align": bullish_align,
        "trend": trend,
        "ret20": ret20, "ret60": ret60, "ret120": ret120, "ret_1y": ret_1y, "ret_5d": ret_5d,
        "momentum_raw": momentum_raw,
        "vol_20d": vol_20d, "vol_1y": vol_1y,
        "mdd_1y": mdd_1y, "dd_20d": dd_20d, "risk_adj_return": risk_adj_return,
        "volume_price_ratio": vp, "turnover_trend": turnover_trend,
        "price_pct": price_pct, "trend_deviation": trend_deviation,
        "pe": pe_value, "pb": pb_value, "pe_pct": pe_pct, "pb_pct": pb_pct, "erp": erp,
        "dividend_yield": div_value, "dividend_pct": div_pct, "val_source": val_source,
        "share_growth": share_growth, "share_available": share_available,
        "main_inflow": main_inflow, "etf_total_mv": etf_total_mv,
        "inflow_ratio": (main_inflow / etf_total_mv)
                        if (main_inflow is not None and etf_total_mv) else None,
    }
