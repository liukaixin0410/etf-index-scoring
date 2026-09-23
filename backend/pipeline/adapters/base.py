# -*- coding: utf-8 -*-
"""适配器公共工具：请求节流、重试、安全数值转换。"""
from __future__ import annotations
import time
import random
import logging
from typing import Any, Callable, Optional

import pandas as pd

from app.config import CFG

log = logging.getLogger("etf.adapters")

_ds = CFG.get("data_source", {})
SLEEP = _ds.get("request_sleep", [0.3, 1.0])
RETRY = int(_ds.get("retry", 2))


def polite_sleep() -> None:
    """每次请求后随机休眠，避免被数据源限流。"""
    time.sleep(random.uniform(float(SLEEP[0]), float(SLEEP[1])))


def csindex_sleep() -> None:
    """中证官网限流严格（高频触发 WAF 403），每次调用后额外节流。"""
    time.sleep(random.uniform(1.4, 2.4))


def call_with_retry(fn: Callable[[], Any], desc: str = "") -> Optional[pd.DataFrame]:
    """带重试的数据源调用；全部失败返回 None 而不是抛异常。

    被限流（403）时退避较长时间（3s/11s/19s），给 WAF 冷却窗口；
    失败不抛异常，由调用方降级或下次采集补齐。
    """
    last_err = None
    for attempt in range(RETRY + 1):
        try:
            df = fn()
            polite_sleep()
            if df is None or (hasattr(df, "empty") and df.empty):
                log.warning("数据源返回空: %s (attempt %d)", desc, attempt + 1)
                return None
            return df
        except Exception as e:  # noqa: BLE001
            last_err = e
            log.warning("数据源调用失败 %s (attempt %d): %s", desc, attempt + 1, e)
            time.sleep(3.0 + attempt * 8.0)
    log.error("数据源最终失败 %s: %s", desc, last_err)
    return None


def to_float(v: Any) -> Optional[float]:
    """把 DataFrame 单元格安全转 float；空值/非法值返回 None。"""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if pd.isna(f):
        return None
    return f


def parse_date(v: Any):
    """转 date；失败返回 None。"""
    try:
        return pd.to_datetime(v).date()
    except Exception:  # noqa: BLE001
        return None
