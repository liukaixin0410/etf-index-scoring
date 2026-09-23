# -*- coding: utf-8 -*-
"""指数前十大权重股适配器（多数据源路由）。

- A 股中证系指数：中证指数公司官方权重（index_stock_cons_weight_csindex）；
- A 股深市/国证系指数（创业板指、深证100、创业板50、国证2000 等，中证官网不覆盖）：
  国证指数官网（cnindex.com.cn）样本权重接口；
- 港股指数（HSI/HSCEI/HSTECH）：跟踪该指数的境内跨境 ETF 季报披露前十大重仓，
  权重取基金占净值比例（与指数权重基本一致，季度更新）；
- 美股指数：标普500/道琼斯取 SSGA 官方 ETF（SPY/DIA）每日持仓明细（含权重），
  纳指100/纳斯达克综合取境内纳指 ETF 季报前十大重仓（纳斯达克综合前十大权重股
  与纳指100前十大完全重合）。
- 债券指数（如 sh000012 国债指数）无股票成分，返回 None。

返回列：component_code / component_name / weight(百分比) / rank_in_index / index_code。
免费源无成分股 PE/盈亏/涨跌幅，这些字段留空（缺数据不凑分）。
"""
from __future__ import annotations
import io
import logging
import re
from datetime import date
from typing import Optional

import pandas as pd
import requests

from .base import call_with_retry, csindex_sleep

log = logging.getLogger("etf.adapters.component")

_UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
}

# 港股指数 → 境内跨境 ETF（季报前十大重仓 ≈ 指数前十大权重）
HK_PROXY_ETF = {
    "HSI": "159920",    # 华夏恒生 ETF（跟踪恒生指数）
    "HSCEI": "510900",  # 易方达恒生 H 股 ETF（跟踪恒生中国企业指数）
    "HSTECH": "513180", # 华夏恒生科技 ETF（跟踪恒生科技指数）
}
# 美股指数 → SSGA 官方 ETF 每日持仓明细（含权重）
SSGA_XLSX = {
    "SPX": "https://www.ssga.com/us/en/intermediary/library-content/products/"
           "fund-data/etfs/us/holdings-daily-us-en-spy.xlsx",
    "DJI": "https://www.ssga.com/us/en/intermediary/library-content/products/"
           "fund-data/etfs/us/holdings-daily-us-en-dia.xlsx",
}
# 美股指数 → 境内 QDII ETF（季报前十大重仓）
US_PROXY_ETF = {
    "NDX": "513100",    # 国泰纳斯达克 100 ETF
    "IXIC": "513100",   # 纳斯达克综合前十大权重股与纳指100前十大重合
}

CNINDEX_URL = "https://www.cnindex.com.cn/sample-detail/detail"


def _csindex_symbol(code: str) -> Optional[str]:
    """指数主键 → 中证官网权重接口所用代码（6 位或 H 段）；非中证指数返回 None。

    支持 sh000300 / sz399006（8位）与 csi931151 / csiH30533（csi 前缀）。
    """
    if code.startswith(("sh", "sz")) and len(code) == 8:
        return code[2:]
    if code.startswith("csi") and len(code) >= 9:
        return code[3:]
    return None


def _to_frame(code: str, rows: list, top_n: int) -> pd.DataFrame:
    """rows: [(component_code, component_name, weight), ...]（权重降序）。

    ETF 季报可能对同一股票重复列示（不同渠道持仓），按成分代码去重保留最大权重。
    """
    best: dict = {}
    for c, n, w in rows:
        if pd.isna(w) or not str(c).strip() or not str(n).strip():
            continue
        cc, nn, ww = str(c).strip(), str(n).strip(), float(w)
        if cc not in best or ww > best[cc][1]:
            best[cc] = (nn, ww)
    merged = sorted(((cc, nn, ww) for cc, (nn, ww) in best.items()),
                    key=lambda x: x[2], reverse=True)[:top_n]
    out = pd.DataFrame(merged, columns=["component_code", "component_name", "weight"])
    out["rank_in_index"] = range(1, len(out) + 1)
    out["index_code"] = code
    return out


# ---------------------------------------------------------------- A 股：中证

def _fetch_csindex(code: str, cs: str, top_n: int) -> Optional[pd.DataFrame]:
    """中证指数公司官方权重（sh 全部 + 中证编制的 sz 行业指数）。

    权重 Excel 托管在 oss-ch.csindex.com.cn（OSS 静态文件，不受官网 WAF 限制）。
    """
    import akshare as ak

    df = call_with_retry(
        lambda: ak.index_stock_cons_weight_csindex(symbol=cs),
        f"中证权重 {code}",
    )
    csindex_sleep()
    if df is None or df.empty or "权重" not in df.columns:
        return None

    work = df.copy()
    work["权重"] = pd.to_numeric(work["权重"], errors="coerce")
    work = work.dropna(subset=["权重"]).sort_values("权重", ascending=False)
    work = work.head(top_n).reset_index(drop=True)
    return _to_frame(code, [
        (r["成分券代码"], r["成分券名称"], r["权重"]) for r in work.to_dict("records")
    ], top_n)


# ----------------------------------------------------------- A 股：国证官网

def _fetch_cnindex(code: str, cs: str, top_n: int) -> Optional[pd.DataFrame]:
    """国证指数官网样本权重（覆盖创业板指/深证100/创业板50/国证2000 等深市指数）。"""
    headers = {**_UA, "Referer": f"https://www.cnindex.com.cn/module/index-detail.html?indexCode={cs}",
               "X-Requested-With": "XMLHttpRequest"}

    def _call() -> Optional[pd.DataFrame]:
        r = requests.get(
            CNINDEX_URL,
            params={"indexcode": cs, "dateStr": date.today().isoformat(),
                    "pageNum": 1, "rows": top_n},
            headers=headers, timeout=20,
        )
        r.raise_for_status()
        payload = r.json()
        rows = ((payload or {}).get("data") or {}).get("rows") or []
        if not rows:
            return None
        data = [(x.get("seccode"), x.get("secname"), x.get("weight")) for x in rows]
        return _to_frame(code, data, top_n)

    return call_with_retry(_call, f"国证权重 {code}")


# ------------------------------------------------- 港股/美股：跨境 ETF 季报

def _quarter_key(label: str):
    """'2026年2季度股票投资明细' → (2026, 2)，无法解析返回 (0, 0)。"""
    m = re.search(r"(\d{4})年(\d)季度", str(label))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _fetch_fund_holdings(code: str, etf_symbol: str, top_n: int) -> Optional[pd.DataFrame]:
    """东财基金季报前十大重仓（港股代码 5 位数字、美股代码为字母 ticker）。"""
    import akshare as ak

    def _call(year: int) -> Optional[pd.DataFrame]:
        df = ak.fund_portfolio_hold_em(symbol=etf_symbol, date=str(year))
        if df is None or df.empty or "季度" not in df.columns:
            return None
        latest = max(df["季度"].unique(), key=_quarter_key)
        if _quarter_key(latest) == (0, 0):
            return None
        work = df[df["季度"] == latest].copy()
        work["占净值比例"] = pd.to_numeric(work["占净值比例"], errors="coerce")
        work = work.dropna(subset=["占净值比例"]).sort_values("占净值比例", ascending=False)
        rows = []
        for r in work.to_dict("records"):
            sec = str(r.get("股票代码", "")).strip()
            name = str(r.get("股票名称", "")).strip()
            if not sec or not name:
                continue
            if sec.isdigit():
                sec = sec.zfill(5)  # 港股 5 位代码
            else:
                # 美股：去交易所后缀后清前导 0（东财伪码 0AMD / 00JD.O）
                base = re.sub(r"\.(OQ|UN|N|O)$", "", sec, flags=re.I)
                stripped = base.lstrip("0")
                if stripped[:1].isalpha():
                    sec = stripped
            rows.append((sec, name, r["占净值比例"]))
        log.info("指数 %s 权重取自 ETF %s 季报 %s", code, etf_symbol, latest)
        return _to_frame(code, rows, top_n)

    df = call_with_retry(lambda: _call(date.today().year), f"季报重仓 {code}<-{etf_symbol}")
    if df is not None:
        return df
    # 年初上一年四季报可能尚未披露完，退回上一年
    return call_with_retry(lambda: _call(date.today().year - 1),
                           f"季报重仓 {code}<-{etf_symbol} 上年")


# --------------------------------------------------------- 美股：SSGA 官方

def _fetch_ssga(code: str, url: str, top_n: int) -> Optional[pd.DataFrame]:
    """SSGA 官方 ETF 每日持仓 Excel（SPY/DIA），表头在第 5 行。"""

    def _call() -> Optional[pd.DataFrame]:
        r = requests.get(url, headers=_UA, timeout=60)
        r.raise_for_status()
        if len(r.content) < 5000:
            return None
        raw = pd.read_excel(io.BytesIO(r.content), sheet_name=0, header=None)
        header_row = raw.index[raw[0].astype(str).str.strip() == "Name"][0]
        work = raw.iloc[header_row + 1:].copy()
        work.columns = raw.iloc[header_row].tolist()
        work = work[["Name", "Ticker", "Weight"]].copy()
        work["Weight"] = pd.to_numeric(work["Weight"], errors="coerce")
        work = work.dropna(subset=["Weight"])
        work = work[work["Ticker"].notna() & (work["Ticker"].astype(str).str.strip() != "")]
        work = work.sort_values("Weight", ascending=False)
        rows = [(str(r["Ticker"]).strip(), str(r["Name"]).strip(), r["Weight"])
                for r in work.to_dict("records")]
        return _to_frame(code, rows, top_n)

    return call_with_retry(_call, f"SSGA持仓 {code}")


# ------------------------------------------------------------------- 入口

def fetch_components(item: dict, top_n: int = 10) -> Optional[pd.DataFrame]:
    """获取指数前 top_n 大权重成分股；无数据源/债券指数返回 None。"""
    code = item["code"]
    market = item.get("market", "")

    if code == "sh000012":
        # 债券指数无股票成分
        log.info("指数 %s 为债券指数，无股票成分股", code)
        return None

    # 1) 显式国证代码优先（国证/深证系走官网，避免在中证 OSS 上 404 重试）
    if item.get("cni_code"):
        df = _fetch_cnindex(code, str(item["cni_code"]), top_n)
        if df is not None:
            return df

    # 2) 中证官网权重（sh/sz 老指数 + csi 前缀的 930/H 段新指数）
    cs = _csindex_symbol(code)
    if cs is not None:
        df = _fetch_csindex(code, cs, top_n)
        if df is not None:
            return df
        # 纯数字 6 位（A股）失败降级国证官网；H 海外段不降级
        if not cs.startswith("H") and code.startswith(("sh", "sz")):
            log.info("指数 %s 中证权重不可用，降级国证官网", code)
            df = _fetch_cnindex(code, cs, top_n)
            if df is not None:
                return df

    # 3) 港股：跨境 ETF 季报前十大重仓
    if market == "港股" or code in HK_PROXY_ETF:
        etf = HK_PROXY_ETF.get(code) or item.get("proxy_etf")
        if etf:
            return _fetch_fund_holdings(code, etf, top_n)

    # 4) 美股：SSGA 官方持仓
    if code in SSGA_XLSX:
        return _fetch_ssga(code, SSGA_XLSX[code], top_n)

    # 5) 美股 / 其他境外：QDII ETF 季报重仓
    if market == "美股" or code in US_PROXY_ETF:
        etf = US_PROXY_ETF.get(code) or item.get("proxy_etf")
        if etf:
            return _fetch_fund_holdings(code, etf, top_n)

    # 6) 显式代理 ETF（恒生主题等免费源无成分接口的指数）
    if item.get("proxy_etf"):
        return _fetch_fund_holdings(code, str(item["proxy_etf"]), top_n)

    log.info("指数 %s 无可用成分股数据源", code)
    return None


# ------------------------------------------------------------------
# 成分股实时行情（腾讯行情批量接口 qt.gtimg.cn，支持 A/港/美股）
# 字段位：~分隔，[32]=涨跌幅%，[38]=换手率，[39]=市盈率(含负值=亏损)
# ------------------------------------------------------------------
TENCENT_QT_URL = "http://qt.gtimg.cn/q="


def _tencent_symbol(code: str) -> Optional[str]:
    """成分股代码 → 腾讯行情代码；无法识别返回 None。

    A股 6 位数字：6 开头 sh、4/8 开头 bj、其余 sz；
    港股：5 位数字直出 hk，4 位数字补零；XXXX.HK 形式转 hk+5 位；
    美股：纯字母 ticker 或带 .O/.N/.OQ/.UN 后缀 → us + ticker。
    """
    c = code.strip()
    if c.isdigit():
        if len(c) == 6:
            if c[0] == "6" or c.startswith(("900", "113", "110")):
                return "sh" + c
            if c[0] in ("4", "8"):
                return "bj" + c
            return "sz" + c
        if len(c) == 5:
            return "hk" + c
        if len(c) == 4:
            return "hk" + c.zfill(5)
        return None
    cu = c.upper()
    # 规整美股东财伪码：先去交易所后缀，再清前导 0（0AMD→AMD、00JD.O→JD）
    _base = re.sub(r"\.(OQ|UN|N|O)$", "", cu)
    if _base != cu:
        _strip = _base.lstrip("0")
        if _strip[:1].isalpha():
            cu = _strip
    elif len(cu) > 1 and cu[0] == "0" and cu[1].isalpha():
        cu = cu[1:]
    if cu.endswith(".HK"):
        digits = cu[:-3]
        return ("hk" + digits.zfill(5)) if digits.isdigit() else None
    for suf in (".OQ", ".UN", ".N", ".O"):
        if cu.endswith(suf):
            return "us" + cu[: -len(suf)]
    if re.match(r"^[A-Z][A-Z0-9.\-]{0,10}$", cu):
        return "us" + cu
    return None


def _parse_tencent_quote(sym: str, payload: str) -> Optional[tuple]:
    """解析腾讯行情单条记录 → (最新价, 涨跌幅%, 市盈率)；无效记录返回 None。"""
    f = payload.split("~")
    if len(f) < 40:
        return None
    price = None
    try:
        if f[3] not in ("", "-"):
            price = float(f[3])
    except (ValueError, IndexError):
        price = None
    chg = None
    try:
        if f[32] not in ("", "-"):
            chg = float(f[32])
    except (ValueError, IndexError):
        chg = None
    pe_idx = 39  # A/港/美股市盈率均在 [39]；[38] 为换手率
    pe = None
    if len(f) > pe_idx:
        try:
            v = float(f[pe_idx])
            if v != 0:  # 保留负值（TTM 亏损），0 表示数据源无值
                pe = v
        except (ValueError, IndexError):
            pe = None
    return price, chg, pe


def fetch_component_quotes(codes: list) -> dict:
    """批量获取成分股当日涨跌幅与动态市盈率。

    返回 {腾讯行情代码: (day_change_pct: float|None, pe: float|None)}；
    调用方用 _tencent_symbol(原始成分代码) 反查（同一股票可能有 00700 /
    0700.HK 两种形态，统一归一到腾讯代码避免重复请求与丢值）。
    腾讯接口每批 50 只，GBK 编码；查不到的代码（v_pv_none_match）自动跳过。
    """
    syms = sorted({s for s in (_tencent_symbol(str(c)) for c in codes) if s})
    out: dict = {}
    for i in range(0, len(syms), 50):
        batch = syms[i:i + 50]

        def _call(batch=batch):
            r = requests.get(TENCENT_QT_URL + ",".join(batch),
                             headers=_UA, timeout=15)
            r.raise_for_status()
            return r.content.decode("gbk", errors="ignore")

        text = call_with_retry(_call, "腾讯成分股行情")
        if not text:
            continue
        for m in re.finditer(r'v_([A-Za-z0-9_]+)="([^"]*)"', text):
            sym, payload = m.group(1), m.group(2)
            if not payload or payload == "1":
                continue
            parsed = _parse_tencent_quote(sym, payload)
            if parsed is not None:
                out[sym] = parsed
    log.info("成分股行情：可识别 %d 只，成功返回 %d 只", len(syms), len(out))
    return out


# ------------------------------------------------------------------
# 近一年历史：日 K 收盘价（价格分位）+ PE(TTM) 序列（PE 分位）
# A/港股：腾讯日 K（A股前复权）+ 百度股市通 PE(TTM)；
# 美股：新浪 stock_us_daily 前复权；PE 无免费历史序列，按价格近似。
# ------------------------------------------------------------------
TENCENT_KLINE_URLS = [
    "https://web.ifzq.gtimg.cn/appstock/app/newfqkline/get",
    "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get",
    "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get",
]


def _tencent_kline_json(sym: str, start: str, end: str, count: int, adjust: str):
    """请求腾讯日 K，返回解析后的 dict；所有域名/重试均失败返回 None。

    旧 fqkline 路径高频访问会被 WAF 拦（HTTP 501 验证页），故优先 newfqkline，
    多域名轮换；501/非 JSON 视为请求失败（返回 None，调用方不得当作无行情）。
    """
    import time as _time
    params = {"param": f"{sym},day,{start},{end},{count},{adjust}"}
    for url in TENCENT_KLINE_URLS:
        for attempt in range(2):
            try:
                r = requests.get(url, params=params, headers=_UA, timeout=15)
                if r.status_code == 501:
                    raise ValueError("tencent WAF 501")
                r.raise_for_status()
                d = r.json()
                if isinstance(d, dict) and d.get("code") == 0:
                    _time.sleep(0.45)  # 节流，降低触发限流概率
                    return d
            except Exception as e:  # noqa: BLE001
                log.debug("腾讯日K %s 失败 %s (第%d次): %s", url.rsplit("/", 2)[-2], sym, attempt + 1, e)
                if attempt < 1:
                    _time.sleep(2.0)
        _time.sleep(0.3)
    return None


def _tencent_kline_closes(sym: str):
    """腾讯日 K 近一年收盘价。A 股取 qfqday（前复权），港股取 day。"""
    from datetime import date as _date, timedelta
    end = _date.today().strftime("%Y-%m-%d")
    start = (_date.today() - timedelta(days=372)).strftime("%Y-%m-%d")
    d = _tencent_kline_json(sym, start, end, 300, "qfq")
    if not d:
        return None
    node = (d.get("data") or {}).get(sym) or {}
    rows = node.get("qfqday") or node.get("day") or []
    closes = []
    for row in rows:
        try:
            closes.append(float(row[2]))  # [date, open, close, high, low, volume]
        except (ValueError, IndexError, TypeError):
            continue
    return closes or None


def _tencent_kline_segment(sym: str, start: str, end: str):
    """腾讯日 K 单段（≤640 根），返回升序 [(date_str, close)]。

    用后复权 hfq：后复权以上市首日为固定基准，分段翻页时各段价格尺度一致，
    可直接拼接；前复权 qfq 每段以段内最新日为基准，跨段拼接会产生价格断层。
    港股无 hfqday 时接口回退 day（真实价，跨段同样一致）。
    返回 None 表示请求失败（限流/网络，调用方应重试整只）；[] 表示确无数据。
    """
    d = _tencent_kline_json(sym, start, end, 640, "hfq")
    if d is None:
        return None
    node = (d.get("data") or {}).get(sym) or {}
    rows = node.get("hfqday") or node.get("qfqday") or node.get("day") or []
    out = []
    for row in rows:
        try:
            out.append((row[0], float(row[2])))
        except (ValueError, IndexError, TypeError):
            continue
    return out


def fetch_stock_daily(sym: str, years: float = 11) -> Optional[pd.DataFrame]:
    """成分股近 years 年日线，返回升序 DataFrame[date, close]。

    一律复权收盘价（分红再投资口径）：sh/sz/bj/hk 用腾讯日 K 分段翻页
    （单段≤640 根约 2.5 年，10 年约 4 段，用后复权保证跨段尺度一致）；
    us 用新浪美股 stock_us_daily(qfq) 全历史（单次返回、单一复权基准，
    无跨段拼接问题）后截断。无数据返回 None。
    """
    from datetime import date as _date, timedelta

    if sym.startswith("us"):
        import time as _time
        import threading
        import akshare as ak

        result: dict = {}

        def _job():
            try:
                result["df"] = ak.stock_us_daily(symbol=sym[2:], adjust="qfq")
            except Exception as e:  # noqa: BLE001
                result["err"] = e

        # 新浪对粉单/欧股 ADR（SAPGY/ENRGY 等）会在 SSL 层永久挂起且不响应
        # socket 超时；用守护线程 + join 硬等待，超时即放弃，线程随进程结束回收。
        t = threading.Thread(target=_job, daemon=True)
        t.start()
        t.join(20)
        if "df" not in result:
            log.debug("新浪美股日K超时/失败 %s", sym)
            return None
        df = result["df"]
        _time.sleep(0.25)
        if df is None or df.empty:
            return None
        work = df[["date", "close"]].copy()
        work["date"] = pd.to_datetime(work["date"])
        cutoff = pd.Timestamp(_date.today() - timedelta(days=int(365 * years)))
        work = work[work["date"] >= cutoff].dropna()
        return work.sort_values("date").reset_index(drop=True) if len(work) else None

    if not sym.startswith(("sh", "sz", "bj", "hk")):
        return None
    end = _date.today()
    cutoff = end - timedelta(days=int(365 * years))
    merged: dict = {}
    for _ in range(8):  # 最多 8 段（约 20 年）防御性上限
        seg = _tencent_kline_segment(sym,
                                     (end - timedelta(days=980)).strftime("%Y-%m-%d"),
                                     end.strftime("%Y-%m-%d"))
        if seg is None:  # 请求失败/限流：不可当作无数据，抛出以保留待重试
            raise RuntimeError(f"腾讯日K请求失败（疑似限流）: {sym}")
        if not seg:  # 空列表＝该代码确无行情
            break
        for ds, c in seg:
            merged[ds] = c
        first = pd.to_datetime(seg[0][0]).date()
        if first <= cutoff:
            break
        nxt = first - timedelta(days=1)
        if nxt >= end:
            break
        end = nxt
    if not merged:
        return None
    s = pd.DataFrame(sorted(merged.items()), columns=["date", "close"])
    s["date"] = pd.to_datetime(s["date"])
    s = s[s["date"] >= pd.Timestamp(cutoff)].reset_index(drop=True)
    return s if len(s) else None


def _sina_us_closes(sym: str):
    """新浪美股日 K（前复权）近一年收盘价；sym 形如 usAAPL。"""
    import time as _time
    import akshare as ak
    ticker = sym[2:]
    try:
        df = ak.stock_us_daily(symbol=ticker, adjust="qfq")
    except Exception as e:
        log.debug("新浪美股日K失败 %s: %s", sym, e)
        return None
    if df is None or df.empty:
        return None
    from datetime import date as _date, timedelta
    cutoff = pd.Timestamp(_date.today() - timedelta(days=372))
    recent = df[pd.to_datetime(df["date"]) >= cutoff]
    closes = [float(x) for x in recent["close"] if pd.notna(x)]
    _time.sleep(0.2)
    return closes or None


def _baidu_valuation_history(sym: str, indicator: str):
    """百度股市通近一年估值序列（市盈率(TTM)/市净率）；仅 A 股(sh/sz/bj)/港股(hk)。

    注意：不过滤负值。PE(TTM) 为负代表 TTM 亏损，调用方据此判断盈亏翻转——
    过滤掉负值会让周期股亏损期消失，PE 分位彻底失真。
    """
    import time as _time
    import akshare as ak
    if sym.startswith(("sh", "sz", "bj")):
        fn, code = ak.stock_zh_valuation_baidu, sym[2:]
    elif sym.startswith("hk"):
        fn, code = ak.stock_hk_valuation_baidu, sym[2:]
    else:
        return None
    try:
        df = fn(symbol=code, indicator=indicator, period="近一年")
    except Exception as e:
        log.debug("百度%s失败 %s: %s", indicator, sym, e)
        return None
    _time.sleep(0.25)  # 百度接口限流保护
    if df is None or df.empty:
        return None
    vals = [float(v) for v in df["value"] if pd.notna(v)]
    return vals or None


def _percentile_rank(series: list, x) -> Optional[float]:
    """x 在历史序列中的百分位（0-100，含等于）；样本不足 30 返回 None。"""
    vals = [v for v in series if v is not None and not pd.isna(v)]
    if len(vals) < 30 or x is None or pd.isna(x):
        return None
    return round(sum(1 for v in vals if v <= x) / len(vals) * 100.0, 1)


def valuation_percentile(series: list, current) -> Optional[float]:
    """盈利类估值（PE）历史分位；当前亏损或窗口内发生盈亏翻转时返回 None。

    PE 在盈利为负时没有经济含义（负 PE、跨正负的百分位均不可比），
    周期股应改用 PB 分位，不能静默丢弃负值硬算。
    """
    vals = [v for v in (series or []) if v is not None and not pd.isna(v)]
    if len(vals) < 30 or current is None or pd.isna(current):
        return None
    if current <= 0 or any(v <= 0 for v in vals):
        return None
    return round(sum(1 for v in vals if v <= current) / len(vals) * 100.0, 1)


def fetch_component_history(syms: list) -> dict:
    """批量获取成分股近一年收盘价序列（价格分位用）。

    返回 {腾讯代码: {"closes": [...] | None}}。单只失败不中断。
    """
    out: dict = {}
    for sym in syms:
        if sym.startswith("us"):
            out[sym] = {"closes": _sina_us_closes(sym)}
        else:
            out[sym] = {"closes": _tencent_kline_closes(sym)}
    n_close = sum(1 for v in out.values() if v["closes"])
    log.info("成分股近一年收盘价：%d/%d 只", n_close, len(syms))
    return out


def fetch_component_valuation(syms: list) -> dict:
    """批量获取成分股近一年 PE(TTM)/PB 序列（百度股市通，A/港股）。

    返回 {腾讯代码: {"pe_hist": [...], "pb_hist": [...]} | None}，
    序列末值即当日值（PE 含亏损负值）；美股无免费序列返回 None。
    """
    out: dict = {}
    for sym in syms:
        if sym.startswith("us"):
            out[sym] = {"pe_hist": None, "pb_hist": None}
            continue
        out[sym] = {
            "pe_hist": _baidu_valuation_history(sym, "市盈率(TTM)"),
            "pb_hist": _baidu_valuation_history(sym, "市净率"),
        }
    n_pe = sum(1 for v in out.values() if v["pe_hist"])
    n_pb = sum(1 for v in out.values() if v["pb_hist"])
    log.info("成分股近一年估值序列：PE %d/%d 只、PB %d/%d 只",
             n_pe, len(syms), n_pb, len(syms))
    return out


# ---- 指数估值：成分股加权合成（行业指数免费历史 PE/PB 的唯一可行口径）----
_BAIDU_VAL_SERIES_CACHE: dict = {}


def baidu_valuation_series(sym: str, indicator: str):
    """百度股市通近一年日频估值序列（含日期、含亏损负值），进程内缓存。

    sym 形如 sh600519/sz000001/hk00700；失败返回 None。
    """
    key = (sym, indicator)
    if key in _BAIDU_VAL_SERIES_CACHE:
        return _BAIDU_VAL_SERIES_CACHE[key]
    import time as _time
    import akshare as ak
    if sym.startswith(("sh", "sz", "bj")):
        fn, code = ak.stock_zh_valuation_baidu, sym[2:]
    elif sym.startswith("hk"):
        fn, code = ak.stock_hk_valuation_baidu, sym[2:]
    else:
        _BAIDU_VAL_SERIES_CACHE[key] = None
        return None
    try:
        df = fn(symbol=code, indicator=indicator, period="近一年")
    except Exception as e:
        log.debug("百度%s序列失败 %s: %s", indicator, sym, e)
        df = None
    _time.sleep(0.25)
    if df is None or df.empty:
        _BAIDU_VAL_SERIES_CACHE[key] = None
        return None
    ser = pd.Series(pd.to_numeric(df["value"], errors="coerce").values,
                    index=pd.to_datetime(df["date"]).dt.date).dropna()
    ser = ser[~ser.index.duplicated(keep="last")].sort_index()
    _BAIDU_VAL_SERIES_CACHE[key] = ser if not ser.empty else None
    return _BAIDU_VAL_SERIES_CACHE[key]


def _market_prefix(code6: str) -> Optional[str]:
    """裸 6 位 A 股代码 → 带交易所前缀（百度接口用）。"""
    if code6.startswith(("0", "3")):
        return "sz" + code6
    if code6.startswith("6"):
        return "sh" + code6
    if code6.startswith(("4", "8")):
        return "bj" + code6
    return None


def synth_index_valuation(components: list, *, min_weight_ratio: float = 0.3,
                          min_members: int = 3) -> Optional[pd.DataFrame]:
    """用前 N 大成分股合成指数近一年日频 PE(TTM)/PB。

    components: [(6位代码, 权重百分数)]。逐日对可得成员做剔亏加权调和平均：
        指数PE = Σwᵢ / Σ(wᵢ/PEᵢ)（PEᵢ≤0 的亏损成员剔除，权重随可得成员归一化），
    当日有效成员权重不足总量 30% 或成员少于 3 只则该日留空。
    口径为"盈利成分加权"近似，与官网整体法在行业指数（前十覆盖 50-80%）偏差约 10%。
    """
    parts_pe, parts_pb, total_w = {}, {}, 0.0
    for code6, weight in components:
        sym = _market_prefix(str(code6))
        w = float(weight or 0.0)
        if not sym or w <= 0:
            continue
        pe = baidu_valuation_series(sym, "市盈率(TTM)")
        pb = baidu_valuation_series(sym, "市净率")
        if pe is not None:
            parts_pe[code6] = (w, pe)
        if pb is not None:
            parts_pb[code6] = (w, pb)
        total_w += w
    if total_w <= 0 or (not parts_pe and not parts_pb):
        return None

    def harmonic(parts: dict) -> pd.Series:
        dates = sorted(set().union(*[set(ser.index) for _, ser in parts.values()]))
        out = {}
        for d in dates:
            num = den = 0.0
            members = 0
            for w, ser in parts.values():
                x = ser.get(d)
                if x is None or pd.isna(x) or x <= 0:
                    continue
                num += w
                den += w / float(x)
                members += 1
            if den > 0 and members >= min_members and num >= min_weight_ratio * total_w:
                out[d] = num / den
        return pd.Series(out).sort_index()

    pe_s = harmonic(parts_pe) if parts_pe else pd.Series(dtype=float)
    pb_s = harmonic(parts_pb) if parts_pb else pd.Series(dtype=float)
    if pe_s.empty and pb_s.empty:
        return None
    df = pd.DataFrame({"pe": pe_s, "pb": pb_s})
    df.index.name = "date"
    return df.reset_index()
