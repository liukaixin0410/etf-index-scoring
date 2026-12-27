# -*- coding: utf-8 -*-
"""多周期历史回测：近 1~20 年（自 N 年前 1 月首个交易日至最新交易日，含今年）
年化收益率 + 区间价格分位（指数 / ETF 通用）。

口径（自然年起点，含当前未结束年度）：
- 终点 = 库内最新一个交易日收盘；
- 近 N 年起点年 = 最新交易日所在年份 - N + 1；起点 = 该年第一个交易日收盘
  （1 月 1 日休市，取当年首个有行情的交易日；指数/基金成立较晚时取库内
  实际最早的交易日，真实起止日期会一并返回，不造数）；
- 年化 = (终点收盘 / 起点收盘) ^ (1/N) - 1（按 N 年几何复利开方，
  区间实际不足 N 年时也按 N 开方，例如近 1 年即区间累计涨跌）；
- 价格分位 = 终点收盘价在同一区间全部交易日收盘价中的百分位（含等于）。
起点年完全无数据，或样本不足（每年 ≥150 个交易日）时对应值置空。

断档处理：相邻日线间隔超过 1 年（晚发布指数的基日占位行、源数据断层）时，
只保留最后一段连续行情，断档之前的孤立占位行不参与年化、逐年统计与走势图，
防止用非真实交易的基点价格冒充长周期历史。
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

from . import models as M

HORIZONS = list(range(1, 21))
SAMPLES_PER_YEAR = 150
# ETF 自身日线落后跟踪指数超过该天数（如快照源故障未追加）时，近 1 年回退指数
ETF_STALE_GAP_DAYS = 10
# 相邻日线间隔超过该天数（约 1 年）视为序列断档。中证官网对晚发布指数会在其
# 真实行情开始前回填几个孤立的基点占位行（如统一出现 2010-09-09、价格恒为
# 基点 1000），与主序列之间隔着数年空洞，不能当作长周期起点或逐年统计样本。
DISCONTINUITY_GAP_DAYS = 365


def drop_disconnected_prefix(
    rows: Sequence[Tuple[date, float]],
    gap_days: int = DISCONTINUITY_GAP_DAYS,
) -> List[Tuple[date, float]]:
    """剔除与最后一段连续行情断开超过 gap_days 的历史前缀。

    日线在正常交易日连续（节假日间隔不超过两周）；若相邻两根 bar 间隔超过
    一年，说明中间年份无真实行情（晚发布指数的基日占位行/源数据断层）。
    此时只保留断档之后的最后一段，避免用孤立基点冒充长周期起点。
    """
    clean = [(d, float(c)) for d, c in rows if c is not None and float(c) > 0]
    if len(clean) < 2:
        return clean
    cut = 0
    for i in range(1, len(clean)):
        if (clean[i][0] - clean[i - 1][0]).days > gap_days:
            cut = i  # 取最后一次断档之后的序列
    return clean[cut:]


def _is_stale(etf_last: Optional[date], index_last: Optional[date]) -> bool:
    """ETF 自身最新日线明显落后于跟踪指数时视为停更。"""
    if etf_last is None or index_last is None:
        return False
    return (index_last - etf_last) > timedelta(days=ETF_STALE_GAP_DAYS)


def _first_bar_on_or_after(dates: Sequence[date], target: date) -> int:
    """日期升序序列中 >= target 的第一个下标；不存在返回 -1。"""
    lo, hi, idx = 0, len(dates) - 1, -1
    while lo <= hi:
        mid = (lo + hi) // 2
        if dates[mid] >= target:
            idx = mid
            hi = mid - 1
        else:
            lo = mid + 1
    return idx


def multi_horizon_stats(rows: Sequence[Tuple[date, float]]) -> List[dict]:
    """rows: 按日期升序的 (trade_date, close)。

    返回近 1~20 年（起点为 N 年前那一年 1 月首个交易日，终点为最新交易日，
    含今年）的年化与区间价格分位，每个年限的真实起止日一并返回。
    """
    out = [{
        "years": n, "annual_return": None, "price_pctile": None,
        "samples": 0, "proxy": False,
        "start_date": None, "end_date": None,
    } for n in HORIZONS]
    # 先剔除与主序列断开超过一年的孤立占位行，避免其被当作长周期起点
    clean = drop_disconnected_prefix(rows)
    if len(clean) < 2:
        return out

    dates = [d for d, _ in clean]
    closes = [c for _, c in clean]

    # 终点：最新交易日（含当前未结束年度）
    end_idx = len(dates) - 1
    end_date, end_close = dates[end_idx], closes[end_idx]

    for i, n in enumerate(HORIZONS):
        start_year = end_date.year - n + 1
        start_idx = _first_bar_on_or_after(dates, date(start_year, 1, 1))
        if start_idx < 0 or start_idx >= end_idx:
            continue
        start_date, start_close = dates[start_idx], closes[start_idx]
        # 起点必须落在目标年份；该年完全无数据（标的成立更晚）时置空。
        if start_date.year != start_year:
            continue
        window = closes[start_idx:end_idx + 1]
        out[i]["samples"] = len(window)
        out[i]["start_date"] = start_date.isoformat()
        out[i]["end_date"] = end_date.isoformat()
        out[i]["annual_return"] = round(
            (end_close / start_close) ** (1.0 / n) - 1.0, 4)
        if len(window) >= n * SAMPLES_PER_YEAR:
            out[i]["price_pctile"] = round(
                sum(1 for c in window if c <= end_close) / len(window) * 100.0, 1)
    return out


def _index_proxy_map() -> dict:
    """配置了 ann_proxy（美股上市长历史 ETF）的海外指数。"""
    try:
        from .config import INDEX_UNIVERSE
        return {it["code"]: it.get("ann_proxy") for it in INDEX_UNIVERSE if it.get("ann_proxy")}
    except Exception:  # noqa: BLE001
        return {}


_PROXY_ROWS_CACHE: dict = {}


def proxy_rows(proxy_symbol: str) -> Optional[List[Tuple[date, float]]]:
    """代理美股 ETF 的前复权日线 (date, close) 列表，带进程内缓存；取不到 None。"""
    if proxy_symbol in _PROXY_ROWS_CACHE:
        return _PROXY_ROWS_CACHE[proxy_symbol]
    rows: Optional[List[Tuple[date, float]]] = None
    try:
        # 惰性导入，避免与 pipeline 采集模块产生循环导入
        from pipeline.adapters.akshare_index import fetch_us_etf_daily
        pdf = fetch_us_etf_daily(proxy_symbol)
        if pdf is not None and len(pdf) >= 2:
            rows = list(zip(pdf["date"], pdf["close"]))
    except Exception:  # noqa: BLE001
        rows = None
    _PROXY_ROWS_CACHE[proxy_symbol] = rows
    return rows


def proxy_horizon_stats(proxy_symbol: str) -> Optional[List[dict]]:
    """代理 ETF 的完整年限统计（含起止日期）；取不到返回 None。"""
    rows = proxy_rows(proxy_symbol)
    if not rows:
        return None
    return multi_horizon_stats(rows)


def proxy_annualized(proxy_symbol: str) -> Optional[dict]:
    """代理 ETF 近 1~20 年年化 {years: annual_return}。

    取该美股上市 ETF 的前复权日线（历史 10–25 年），用同一 multi_horizon_stats
    口径计算全部年限；取不到返回 None。
    """
    stats = proxy_horizon_stats(proxy_symbol)
    if not stats:
        return None
    return {h["years"]: h["annual_return"] for h in stats}


def _yearly_breakdown(rows: Sequence[Tuple[date, float]]) -> dict:
    """按自然年分组，返回每年的收益/回撤/振幅及极值发生日期。

    字段：
    - year_return：当年最后交易日收盘 / 上一年最后交易日收盘 − 1；
      序列中最早一年因无上年末收盘，以当年首个交易日收盘为基准；
    - max_drawdown：年内“先峰后谷”的最大跌幅（≤0），基于日收盘价；
      mdd_peak_date/mdd_trough_date 为峰、谷收盘实际出现的交易日；
      全年未下跌（mdd=0）时两个日期为 None；
    - range_gain：年内“先低后高”的最大可实现涨幅（≥0），即任一时点收盘
      相对此前（含当日）最低收盘的最大涨幅；有正涨幅时低点日期必然早于
      高点日期，保证该区间在时间上真实可实现。
      range_low_date/range_high_date 为该次上涨实际配对的低点日、高点日。
      全年单边下跌、从未出现正涨幅时 range_gain=0 且两个日期为 None。
    极值并列时取最早出现的交易日。
    """
    by_year: dict = {}
    for d, c in drop_disconnected_prefix(rows):
        by_year.setdefault(d.year, []).append((d, c))
    out = {}
    prev_year_last = None
    for y in sorted(by_year):
        series = by_year[y]  # 日期升序
        peak, peak_date = series[0][1], series[0][0]
        mdd = 0.0
        trough_date = None
        mdd_peak_date = None  # 最深回撤对应的峰必须与谷配对，不能被之后的新高覆盖
        for d, c in series:
            if c > peak:
                peak, peak_date = c, d
            dd = c / peak - 1.0
            if dd < mdd:
                mdd = dd
                trough_date = d
                mdd_peak_date = peak_date
        # 区间涨幅：只允许“先低后高”。滚动跟踪截至当日的最低收盘，
        # 记录当日相对该低点的最大涨幅；配对日期随涨幅快照锁定。
        run_min, run_min_date = series[0][1], series[0][0]
        range_gain = 0.0
        range_low_date = None
        range_high_date = None
        for d, c in series:
            if c < run_min:
                run_min, run_min_date = c, d
            gain = c / run_min - 1.0
            if gain > range_gain:
                range_gain = gain
                range_low_date = run_min_date
                range_high_date = d
        # 年度涨跌幅基准：优先上一年最后收盘；首年退化为当年首个收盘
        base = prev_year_last if prev_year_last else series[0][1]
        last_close = series[-1][1]
        year_return = last_close / base - 1.0 if base else None
        has_drawdown = trough_date is not None
        out[y] = {
            "year_return": round(year_return, 4) if year_return is not None else None,
            "max_drawdown": round(mdd, 4),
            "range_gain": round(range_gain, 4),
            "samples": len(series),
            "mdd_peak_date": mdd_peak_date.isoformat() if has_drawdown else None,
            "mdd_trough_date": trough_date.isoformat() if has_drawdown else None,
            "range_low_date": range_low_date.isoformat() if range_low_date else None,
            "range_high_date": range_high_date.isoformat() if range_high_date else None,
        }
        prev_year_last = last_close
    return out


def yearly_risk_stats(
    rows: Sequence[Tuple[date, float]],
    proxy_symbol: Optional[str] = None,
    n_years: int = 20,
) -> List[dict]:
    """近 n_years 个自然年（含当年 YTD）逐年回撤/区间涨幅。

    优先用 rows（指数日线）；缺该年数据且配置了代理时，用代理 ETF 日线补齐。
    无数据的年份两项指标置空。返回按年份升序的列表。
    """
    own = _yearly_breakdown(rows)
    proxy_per = _yearly_breakdown(proxy_rows(proxy_symbol)) if proxy_symbol else {}
    years_src = own or proxy_per
    if not years_src:
        return []
    latest = max(years_src)
    out = []
    for y in range(latest - n_years + 1, latest + 1):
        st = own.get(y)
        is_proxy = False
        if st is None and y in proxy_per:
            st = proxy_per[y]
            is_proxy = True
        out.append({
            "year": y,
            "year_return": st["year_return"] if st else None,
            "max_drawdown": st["max_drawdown"] if st else None,
            "range_gain": st["range_gain"] if st else None,
            "samples": st["samples"] if st else 0,
            "proxy": is_proxy,
            "mdd_peak_date": st["mdd_peak_date"] if st else None,
            "mdd_trough_date": st["mdd_trough_date"] if st else None,
            "range_low_date": st["range_low_date"] if st else None,
            "range_high_date": st["range_high_date"] if st else None,
        })
    return out


def price_history(
    rows: Sequence[Tuple[date, float]], years: int = 20
) -> List[Tuple[str, float]]:
    """近 years 年（滚动窗口，含当前未结束年度，截至最新交易日）日线收盘序列。

    用于详情页价格走势图；历史不足 years 年时返回全部可得数据。
    返回 [[ISO日期, 收盘价], ...]，日期升序。
    """
    clean = drop_disconnected_prefix(rows)
    if not clean:
        return []
    last_date = clean[-1][0]
    try:
        cutoff = last_date.replace(year=last_date.year - years)
    except ValueError:  # 2/29 回退
        cutoff = last_date.replace(year=last_date.year - years, day=28)
    return [(d.isoformat(), round(c, 2)) for d, c in clean if d >= cutoff]


def index_performance(db: Session, code: str) -> Optional[dict]:
    rows = (db.query(M.IndexDailyBar.trade_date, M.IndexDailyBar.close)
            .filter_by(index_code=code)
            .order_by(M.IndexDailyBar.trade_date).all())
    if not rows:
        return None
    horizons = multi_horizon_stats(rows)

    # 库内指数日线不足的年限：海外指数用代理美股 ETF 的年化补齐（全部 1~20 年）
    proxy = _index_proxy_map().get(code)
    info = db.get(M.IndexInfo, code)
    if proxy and info is not None:
        proxy_stats = proxy_horizon_stats(proxy)
        proxy_vals = {h["years"]: h for h in proxy_stats} if proxy_stats else None
        for h in horizons:
            if h["annual_return"] is not None:
                continue
            n = h["years"]
            ph = proxy_vals.get(n) if proxy_vals else None
            v = ph["annual_return"] if ph else None
            if v is None and n in (1, 3, 5, 10):
                # 实时代理取不到时，回退采集时落库的值（无起止日期）
                v = getattr(info, f"ret_{n}y", None)
            if v is not None:
                h["annual_return"] = round(float(v), 4)
                h["proxy"] = True
                if ph:
                    h["start_date"] = ph["start_date"]
                    h["end_date"] = ph["end_date"]

    return {
        "as_of": rows[-1][0].isoformat(),
        "horizons": horizons,
        "yearly": yearly_risk_stats(rows, proxy),
        "price_history": price_history(rows),
        "proxy_note": "部分长周期年化以同源美股 ETF 近似" if proxy else None,
    }


def etf_performance_horizons(
    db: Session, code: str,
    etf_rows: Optional[Sequence[Tuple[date, float]]] = None,
) -> Optional[List[dict]]:
    """ETF 逐年统计（1~20 年）：

    近 1 年用 ETF 自身收盘价；更长年限（2~20 年）优先用其跟踪指数的日线，
    规避 ETF 历史日线因份额折算/源口径切换造成的价格断层；
    跟踪指数缺该年限数据时回退 ETF 自身价格。每个 horizon 额外带 source
    （"index" / "etf"）标识年化与价格分位的取值来源。
    """
    if etf_rows is None:
        etf_rows = (db.query(M.EtfDailyBar.trade_date, M.EtfDailyBar.close)
                    .filter_by(etf_code=code)
                    .order_by(M.EtfDailyBar.trade_date).all())
    if not etf_rows:
        return None

    horizons = multi_horizon_stats(etf_rows)

    info = db.get(M.EtfInfo, code)
    idx_rows: Optional[Sequence[Tuple[date, float]]] = None
    if info is not None and info.index_code:
        idx_rows = (db.query(M.IndexDailyBar.trade_date, M.IndexDailyBar.close)
                    .filter_by(index_code=info.index_code)
                    .order_by(M.IndexDailyBar.trade_date).all()) or None
    idx_horizons = multi_horizon_stats(idx_rows) if idx_rows else None

    # ETF 自身日线停更（明显落后跟踪指数）时，近 1 年也改用指数，避免展示陈旧收益
    stale_1y = _is_stale(etf_rows[-1][0], idx_rows[-1][0] if idx_rows else None)

    for h in horizons:
        h["source"] = "etf"
        n = h["years"]
        if idx_horizons is None:
            continue
        # 近 1 年：ETF 自身日线新鲜时用自身；停更时回退指数。2~20 年始终优先指数。
        if n == 1 and not stale_1y:
            continue
        ih = idx_horizons[n - 1]
        if ih["annual_return"] is not None:
            h["annual_return"] = ih["annual_return"]
            h["price_pctile"] = ih["price_pctile"]
            h["samples"] = ih["samples"]
            h["start_date"] = ih["start_date"]
            h["end_date"] = ih["end_date"]
            h["source"] = "index"
    return horizons


def etf_performance(db: Session, code: str) -> Optional[dict]:
    rows = (db.query(M.EtfDailyBar.trade_date, M.EtfDailyBar.close)
            .filter_by(etf_code=code)
            .order_by(M.EtfDailyBar.trade_date).all())
    if not rows:
        return None

    # 逐年回撤/区间涨幅：优先用跟踪指数日线（口径与长周期年化一致），
    # 指数缺失时回退 ETF 自身收盘价。
    info = db.get(M.EtfInfo, code)
    idx_rows = None
    proxy = None
    if info is not None and info.index_code:
        idx_rows = (db.query(M.IndexDailyBar.trade_date, M.IndexDailyBar.close)
                    .filter_by(index_code=info.index_code)
                    .order_by(M.IndexDailyBar.trade_date).all()) or None
        proxy = _index_proxy_map().get(info.index_code)
    yearly = (yearly_risk_stats(idx_rows, proxy)
              if idx_rows else yearly_risk_stats(rows))

    return {
        "as_of": rows[-1][0].isoformat(),
        "horizons": etf_performance_horizons(db, code, etf_rows=rows),
        "yearly": yearly,
        "proxy_note": None,
    }
