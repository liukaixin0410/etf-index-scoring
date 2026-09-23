# -*- coding: utf-8 -*-
"""指数编制方案适配器。

数据来源（按优先级）：
1. config.index_universe 静态字段：国证/深证系与境外指数，编制方案在配置中维护；
2. 中证指数公司官网 index-basic-info 接口：自动返回基日/基点/发布日/调样频率/
   成分数量/中文编制简介（覆盖大部分中证编制的 A 股指数）。

返回 dict：index_full_name/base_date/base_point/publish_date/rebalance_freq/
          cons_number/methodology/methodology_url/publisher；无数据返回 None。
"""
from __future__ import annotations
import logging
from typing import Optional

import requests

from .base import call_with_retry, csindex_sleep

log = logging.getLogger("etf.adapters.methodology")

_UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
}
_CS_URL = "https://www.csindex.com.cn/csindex-home/indexInfo/index-basic-info/{cs}"
_CNI_URL = "https://www.cnindex.com.cn/index-intro"

# 中证官网 WAF 依赖会话 Cookie，全模块复用一个预热过的 Session
_CS_SESSION: Optional[requests.Session] = None
# 触发 403 后的熔断时间戳：熔断期内不再打 basic-info，避免持续请求延长封禁
_BLOCKED_UNTIL = 0.0


def _cs_session() -> requests.Session:
    global _CS_SESSION
    if _CS_SESSION is None:
        s = requests.Session()
        s.headers.update(_UA)
        try:
            s.get("https://www.csindex.com.cn/", timeout=20)
        except Exception as e:  # noqa: BLE001
            log.warning("中证官网预热失败: %s", e)
        _CS_SESSION = s
    return _CS_SESSION

# config 静态字段 → 模型字段
_STATIC_KEYS = {
    "full_name": "index_full_name", "base_date": "base_date", "base_point": "base_point",
    "publish_date": "publish_date", "rebalance_freq": "rebalance_freq",
    "cons_number": "cons_number", "methodology": "methodology",
    "methodology_url": "methodology_url", "publisher": "publisher",
}


def csindex_code(code: str) -> Optional[str]:
    """指数主键 → 中证官网 6 位（含 H 段）代码；非中证指数返回 None。

    支持 sh000300 / sz399006（8位）与 csi931151 / csiH30533（csi 前缀）。
    """
    if code.startswith(("sh", "sz")) and len(code) == 8:
        return code[2:]
    if code.startswith("csi") and len(code) >= 9:
        return code[3:]
    return None


def _from_static(item: dict) -> Optional[dict]:
    if not item.get("methodology"):
        return None
    out = {v: item.get(k) for k, v in _STATIC_KEYS.items()}
    out.setdefault("publisher", item.get("publisher"))
    return out


def _fetch_csindex(cs: str, *, slow: bool = False) -> Optional[dict]:
    """中证官网指数基本信息（编制简介/基日/基点/调样频率）。

    basic-info 路径限流极严（高频 403，冷却约 10 分钟），主采集快速失败、
    由慢速补采脚本（slow=True 时长间隔+遇限流长冷却）回填。
    """
    import time

    global _BLOCKED_UNTIL
    if not slow and time.time() < _BLOCKED_UNTIL:
        return None  # 熔断期内快速跳过，由慢速补采回填

    try:
        r = _cs_session().get(
            _CS_URL.format(cs=cs),
            headers={"Referer": "https://www.csindex.com.cn/",
                     "Accept": "application/json, text/plain, */*"},
            timeout=15,
        )
        blocked = (r.status_code == 403
                   or "attack" in r.text[:200].lower()
                   or "<html" in r.text[:200].lower())
        if blocked:
            _BLOCKED_UNTIL = time.time() + 600
            if slow:
                log.warning("中证编制方案 %s 被限流，冷却 240s 后继续", cs)
                time.sleep(240)
                return None  # 下一轮补采再试
            log.warning("中证编制方案 %s 被限流，熔断 10 分钟待慢速补采", cs)
            return None
        r.raise_for_status()
        d = (r.json() or {}).get("data")
        if not d or not d.get("indexCnDesc"):
            return None
        return {
            "index_full_name": d.get("indexFullNameCn"),
            "base_date": d.get("basicDate"),
            "base_point": (str(d["basicIndex"]) if d.get("basicIndex") is not None else None),
            "publish_date": d.get("publishDate"),
            "rebalance_freq": d.get("adjFreqCn"),
            "cons_number": d.get("consNumber"),
            "methodology": d.get("indexCnDesc"),
            "methodology_url": f"https://www.csindex.com.cn/#/indices/family/detail?indexCode={cs}",
            "publisher": "中证指数有限公司",
        }
    except Exception as e:  # noqa: BLE001
        log.warning("中证编制方案 %s 请求失败: %s", cs, e)
        if slow:
            time.sleep(60)
        return None
    finally:
        if slow:
            time.sleep(8)
        else:
            csindex_sleep()


def _fetch_cni(cni_code: str) -> Optional[dict]:
    """国证指数官网指数简介接口（/index-intro）。

    返回字段：xyfw 选样范围 / xygz 选样规则 / jsfs 计算方式 / jsjj 指数简介 /
              jr 基日 / jd 基点 / fbrq 发布日期。
    """

    def _call() -> Optional[dict]:
        r = requests.get(
            _CNI_URL,
            params={"indexcode": cni_code},
            headers={**_UA, "Referer": "https://www.cnindex.com.cn/",
                     "X-Requested-With": "XMLHttpRequest"},
            timeout=15,
        )
        r.raise_for_status()
        d = (r.json() or {}).get("data")
        if not d or not d.get("jsjj"):
            return None
        parts = [d.get("jsjj", "").strip()]
        if d.get("xyfw"):
            parts.append(f"【选样范围】{d['xyfw'].strip()}")
        if d.get("xygz"):
            parts.append(f"【选样方法】{d['xygz'].strip()}")
        if d.get("jsfs"):
            parts.append(f"【计算方式】{str(d['jsfs']).strip()}")
        base_point = d.get("jd")
        return {
            "index_full_name": None,
            "base_date": d.get("jr"),
            "base_point": (str(base_point) if base_point is not None else None),
            "publish_date": d.get("fbrq"),
            "rebalance_freq": "每半年审核一次样本",
            "cons_number": None,
            "methodology": "\n".join(p for p in parts if p),
            "methodology_url": f"https://www.cnindex.com.cn/module/index-detail.html?indexCode={cni_code}",
            "publisher": "深圳证券信息有限公司（国证指数）",
        }

    return call_with_retry(_call, f"国证编制方案 {cni_code}")


def fetch_csindex_cons_number(cs: str) -> Optional[int]:
    """中证官网最新月度权重文件（OSS 静态文件，不经 basic-info WAF）中的成分券数量。"""
    import akshare as ak

    def _call() -> Optional[int]:
        df = ak.index_stock_cons_weight_csindex(symbol=str(cs))
        return int(len(df)) if df is not None and len(df) else None

    try:
        n = call_with_retry(_call, f"csindex 成分数 {cs}")
        return n or None
    except Exception as e:  # noqa: BLE001
        log.warning("中证成分数 %s 获取失败: %s", cs, e)
        return None
    finally:
        csindex_sleep()


def fetch_methodology(item: dict, *, slow: bool = False) -> Optional[dict]:
    """获取指数编制方案；优先级：静态配置 > 国证官网 > 中证官网。

    slow=True 供慢速补采：中证 basic-info 遇限流长冷却（240s）后继续。
    """
    static = _from_static(item)
    if static is not None:
        return static

    code = item["code"]
    # 国证/深证系：config 显式 cni_code，或深市 399/980 段
    cni_code = item.get("cni_code")
    if cni_code:
        data = _fetch_cni(str(cni_code))
        if data is not None:
            return data

    cs = csindex_code(code)
    if cs is not None:
        data = _fetch_csindex(cs, slow=slow)
        if data is not None:
            return data
        if not slow:
            log.info("指数 %s 中证官网无编制方案（国证/境外系需静态配置）", code)
    return None
