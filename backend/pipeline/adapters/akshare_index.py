# -*- coding: utf-8 -*-
"""指数行情与估值适配器：A 股 / 港股 / 美股 分源获取，em 失败自动回退 sina。"""
from __future__ import annotations
import logging
from datetime import date
from typing import Optional

import pandas as pd

from .base import call_with_retry, csindex_sleep

log = logging.getLogger("etf.adapters.index")


def _normalize_bars(df: pd.DataFrame) -> pd.DataFrame:
    """统一各市场日线列为 date/open/high/low/close/volume。"""
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["date"]).dt.date
    for col in ["open", "high", "low", "close", "volume"]:
        out[col] = pd.to_numeric(df[col], errors="coerce")
    return out.dropna(subset=["close"]).reset_index(drop=True)


def _csindex_bars(cs_code: str, code: str) -> Optional[pd.DataFrame]:
    """中证指数公司官网日线（覆盖 930/931/932 新行业主题与 H 海外段，新浪不支持）。

    直连 perf/index-perf 接口并复用预热 Session（akshare 裸请求无 Cookie 易被 WAF 拦）。
    返回统一列 date/open/high/low/close/volume；近 16 年历史支撑分位评分。
    """
    from datetime import date, timedelta
    from .akshare_methodology import _cs_session

    end = date.today().strftime("%Y%m%d")
    start = (date.today() - timedelta(days=365 * 16)).strftime("%Y%m%d")

    def _call() -> Optional[pd.DataFrame]:
        r = _cs_session().get(
            "https://www.csindex.com.cn/csindex-home/perf/index-perf",
            params={"indexCode": cs_code, "startDate": start, "endDate": end},
            headers={"Referer": "https://www.csindex.com.cn/",
                     "Accept": "application/json, text/plain, */*"},
            timeout=20,
        )
        r.raise_for_status()
        if "attack" in r.text[:200].lower() or "<html" in r.text[:200].lower():
            raise RuntimeError("中证官网 WAF 拦截页")
        rows = (r.json() or {}).get("data")
        if not rows:
            return None
        out = pd.DataFrame({
            "date": [x["tradeDate"] for x in rows],
            "open": [x.get("open") for x in rows],
            "high": [x.get("high") for x in rows],
            "low": [x.get("low") for x in rows],
            "close": [x.get("close") for x in rows],
            "volume": [x.get("tradingVol") for x in rows],
        })
        return out

    data = call_with_retry(_call, f"中证官网日线 {code}")
    csindex_sleep()
    return data


def fetch_csindex_window(cs_code: str, code: str,
                         start: date, end: date) -> Optional[pd.DataFrame]:
    """单个时间窗的中证 perf 日线（长窗口会被接口截断，需分段拉取）。返回统一列。"""
    from .akshare_methodology import _cs_session

    def _call() -> Optional[pd.DataFrame]:
        r = _cs_session().get(
            "https://www.csindex.com.cn/csindex-home/perf/index-perf",
            params={"indexCode": cs_code,
                    "startDate": start.strftime("%Y%m%d"),
                    "endDate": end.strftime("%Y%m%d")},
            headers={"Referer": "https://www.csindex.com.cn/",
                     "Accept": "application/json, text/plain, */*"},
            timeout=20,
        )
        r.raise_for_status()
        if "attack" in r.text[:200].lower() or "<html" in r.text[:200].lower():
            raise RuntimeError("中证官网 WAF 拦截页")
        rows = (r.json() or {}).get("data")
        if not rows:
            return None
        return pd.DataFrame({
            "date": [x["tradeDate"] for x in rows],
            "open": [x.get("open") for x in rows],
            "high": [x.get("high") for x in rows],
            "low": [x.get("low") for x in rows],
            "close": [x.get("close") for x in rows],
            "volume": [x.get("tradingVol") for x in rows],
        })

    data = call_with_retry(_call, f"中证官网日线 {code} {start if not hasattr(start, 'year') else start.year}")
    csindex_sleep()
    return _normalize_bars(data) if data is not None and not data.empty else None


def fetch_csindex_windows(cs_code: str, code: str,
                          start_year: int, end_year: int,
                          chunk_years: int = 5) -> Optional[pd.DataFrame]:
    """按 chunk_years 分段拉取中证日线并合并去重，规避长窗口截断。"""
    from datetime import date as _date
    frames = []
    y = start_year
    while y <= end_year:
        y2 = min(y + chunk_years - 1, end_year)
        df = fetch_csindex_window(cs_code, code,
                                  _date(y, 1, 1), _date(y2, 12, 31))
        if df is not None and not df.empty:
            frames.append(df)
        y = y2 + 1
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True)
    out = out.drop_duplicates(subset=["date"]).sort_values("date").reset_index(drop=True)
    return out


_US_ETF_DAILY_CACHE: dict = {}


def fetch_us_etf_daily(symbol: str) -> Optional[pd.DataFrame]:
    """美股上市 ETF 全历史前复权日线（新浪），用于指数长年年化的投资代理
    （XBI/XOP/IBB/EWJ/EWG/EWQ/EWZ/KSA/CHIQ 等，历史 10-25 年）。"""
    import time
    import akshare as ak

    if symbol in _US_ETF_DAILY_CACHE:
        return _US_ETF_DAILY_CACHE[symbol]

    def _call() -> Optional[pd.DataFrame]:
        df = ak.stock_us_daily(symbol=symbol, adjust="qfq")
        if df is None or df.empty:
            return None
        return df[["date", "open", "high", "low", "close", "volume"]]

    df = call_with_retry(_call, f"美股ETF日线 {symbol}")
    time.sleep(0.3)
    out = _normalize_bars(df) if df is not None and not df.empty else None
    _US_ETF_DAILY_CACHE[symbol] = out
    return out


def _cni_bars(cni_code: str, code: str) -> Optional[pd.DataFrame]:
    """国证指数官网日线（深市/国证系新浪缺失时的备用源）。"""
    import akshare as ak
    from datetime import date, timedelta

    end = date.today().strftime("%Y%m%d")
    start = (date.today() - timedelta(days=365 * 16)).strftime("%Y%m%d")

    def _call() -> Optional[pd.DataFrame]:
        df = ak.index_hist_cni(symbol=cni_code, start_date=start, end_date=end)
        if df is None or df.empty or "收盘价" not in df.columns:
            return None
        return pd.DataFrame({
            "date": df["日期"],
            "open": df.get("开盘价"),
            "high": df.get("最高价"),
            "low": df.get("最低价"),
            "close": df["收盘价"],
            "volume": df.get("成交量"),
        })

    return call_with_retry(_call, f"国证官网日线 {code}")


def _proxy_etf_bars(etf_code: str, code: str) -> Optional[pd.DataFrame]:
    """用跟踪该指数的最老 ETF 日线代理指数行情（恒生主题指数等免费源无长历史时）。"""
    from .akshare_etf import fetch_etf_daily

    df = fetch_etf_daily(etf_code)
    if df is None or df.empty:
        return None
    log.info("指数 %s 行情由代理 ETF %s 日线提供", code, etf_code)
    out = pd.DataFrame({
        "date": df["date"],
        "open": df["close"], "high": df["close"],
        "low": df["close"], "close": df["close"],
        "volume": None,
    })
    return out


def fetch_index_daily(item: dict) -> Optional[pd.DataFrame]:
    """按市场获取指数日线，返回统一列 DataFrame。

    item: config.index_universe 单项，含 code/market 及行情源字段
          （csindex_code/sina_cn/sina_hk/sina_us/sina_global/cni_code/proxy_etf）。
    """
    import akshare as ak

    market = item.get("market")
    code = item["code"]
    df = None

    # 中证官网 perf 接口覆盖 930/931/932 新行业主题、H 海外段，以及 000/950/990 段
    cs = item.get("csindex_code")
    if not cs and market == "A股":
        from .akshare_methodology import csindex_code
        cs = csindex_code(code)
    if cs:
        df = _csindex_bars(str(cs), code)
    if df is None and market == "A股" and item.get("sina_cn"):
        df = call_with_retry(
            lambda: ak.stock_zh_index_daily(symbol=item["sina_cn"]),
            f"A股日线 {code}",
        )
        if df is None and item.get("cni_code"):
            df = _cni_bars(str(item["cni_code"]), code)
    if df is None and market == "港股" and item.get("sina_hk"):
        df = call_with_retry(
            lambda: ak.stock_hk_index_daily_sina(symbol=item["sina_hk"]),
            f"港股日线 {code}",
        )
    if df is None and market == "美股" and item.get("sina_us"):
        df = call_with_retry(
            lambda: ak.index_us_stock_sina(symbol=item["sina_us"]),
            f"美股日线 {code}",
        )
    if df is None and item.get("sina_global"):
        # 新浪全球指数（日经/德国/法国/英国/韩国/印度/台湾/欧洲/澳洲等），symbol 为中文名
        df = call_with_retry(
            lambda: ak.index_global_hist_sina(symbol=item["sina_global"]),
            f"全球指数日线 {code}",
        )
    if df is None and item.get("cni_code"):
        df = _cni_bars(str(item["cni_code"]), code)
    if df is None and item.get("proxy_etf"):
        df = _proxy_etf_bars(str(item["proxy_etf"]), code)
    if df is None:
        log.error("指数 %s 缺少可用行情源", code)
        return None

    if df is None or df.empty:
        return None
    bars = _normalize_bars(df)
    bars["index_code"] = code
    return bars


def fetch_index_pe(lg_name: str) -> Optional[pd.DataFrame]:
    """乐咕乐股指数 PE（月频），返回 date/pe(TTM)。"""
    if not lg_name:
        return None
    import akshare as ak

    df = call_with_retry(
        lambda: ak.stock_index_pe_lg(symbol=lg_name), f"PE {lg_name}"
    )
    if df is None or df.empty:
        return None
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["日期"]).dt.date
    out["pe"] = pd.to_numeric(df.get("滚动市盈率"), errors="coerce")
    return out.dropna(subset=["pe"]).reset_index(drop=True)


def fetch_index_pb(lg_name: str) -> Optional[pd.DataFrame]:
    """乐咕乐股指数 PB（月频），返回 date/pb。"""
    if not lg_name:
        return None
    import akshare as ak

    df = call_with_retry(
        lambda: ak.stock_index_pb_lg(symbol=lg_name), f"PB {lg_name}"
    )
    if df is None or df.empty:
        return None
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["日期"]).dt.date
    out["pb"] = pd.to_numeric(df.get("市净率"), errors="coerce")
    return out.dropna(subset=["pb"]).reset_index(drop=True)


def fetch_csindex_valuation(cs_code: str) -> Optional[pd.DataFrame]:
    """中证官网指标文件（近 20 个交易日）：PE-TTM(市盈率2)、股息率(股息率1)。

    返回 date/pe/dividend_yield；OSS 静态文件不受官网 WAF 限制。
    历史窗口随每日采集自然积累，用于股息率分位与当日权威 PE 校准。
    """
    import akshare as ak

    df = call_with_retry(
        lambda: ak.stock_zh_index_value_csindex(symbol=str(cs_code)),
        f"csindex valuation {cs_code}",
    )
    if df is None or df.empty:
        return None
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["日期"]).dt.date
    out["pe"] = pd.to_numeric(df.get("市盈率2"), errors="coerce")
    out["dividend_yield"] = pd.to_numeric(df.get("股息率1"), errors="coerce")
    csindex_sleep()
    return out.dropna(subset=["pe", "dividend_yield"], how="all").reset_index(drop=True)
