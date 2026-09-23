# -*- coding: utf-8 -*-
"""宏观数据适配器：中美国债收益率、美元汇率、A 股 QVIX 恐慌指标。"""
from __future__ import annotations
import logging
from typing import Optional

import pandas as pd

from .base import call_with_retry

log = logging.getLogger("etf.adapters.macro")


def fetch_bond_rates() -> Optional[pd.DataFrame]:
    """中美国债收益率，返回 date/cn_10y/us_10y。"""
    import akshare as ak

    df = call_with_retry(
        lambda: ak.bond_zh_us_rate(start_date="20150101"), "中美国债收益率"
    )
    if df is None or df.empty:
        return None
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["日期"]).dt.date
    out["cn_10y"] = pd.to_numeric(df.get("中国国债收益率10年"), errors="coerce")
    out["us_10y"] = pd.to_numeric(df.get("美国国债收益率10年"), errors="coerce")
    return out.dropna(how="all", subset=["cn_10y", "us_10y"]).reset_index(drop=True)


def fetch_fx_usd() -> Optional[pd.DataFrame]:
    """美元兑人民币汇率（央行中间价），返回 date/fx。

    注意：免费源该序列可能停更，评分侧据最后日期判断是否失效并重分配权重。
    """
    import akshare as ak

    df = call_with_retry(
        lambda: ak.currency_boc_sina(symbol="美元"), "美元汇率"
    )
    if df is None or df.empty:
        return None
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["日期"]).dt.date
    out["fx"] = pd.to_numeric(df.get("央行中间价"), errors="coerce")
    return out.dropna(subset=["fx"]).reset_index(drop=True)


def fetch_qvix() -> Optional[pd.DataFrame]:
    """50ETF 期权隐含波动率（A 股恐慌指标），返回 date/qvix。"""
    import akshare as ak

    df = call_with_retry(lambda: ak.index_option_50etf_qvix(), "QVIX")
    if df is None or df.empty:
        return None
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["date"]).dt.date
    out["qvix"] = pd.to_numeric(df["close"], errors="coerce")
    return out.dropna(subset=["qvix"]).reset_index(drop=True)
