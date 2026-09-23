# -*- coding: utf-8 -*-
"""ETF 全市场快照适配器：fund_etf_spot_em + 名称关键词映射到种子指数。

溢价率约定：东财"基金折价率"为负表示溢价，故 premium = -基金折价率 / 100。
买卖价差：spread_bp = (卖一 - 买一) / 买一 × 10000。
"""
from __future__ import annotations
import logging
from typing import Optional

import pandas as pd

from .base import call_with_retry, to_float

log = logging.getLogger("etf.adapters.etf")

# 关键词规则：(种子指数 code, 包含词, 排除词)；顺序即优先级，先具体后宽泛。
# 命中任一包含词、且不命中任何排除词才关联；跟踪其他编制指数（行业/风格/跨市变体）的 ETF 不关联。
KEYWORD_RULES = [
    # ---------------- 海外：先具体后宽泛 ----------------
    ("HSTECH", ["恒生科技", "恒科"], ["港股通"]),
    ("HSCEI", ["恒生国企", "国企指数", "H股", "恒生中国企业", "恒生H股"], []),
    ("HSI", ["恒生指数", "恒生ETF", "恒指港股通", "港股通恒生", "恒指"],
     ["科技", "医药", "医疗", "生物", "创新药", "消费", "央企", "红利",
      "互联网", "金融", "地产", "高股息", "50"]),
    ("IXIC", ["纳斯达克综合", "纳指综合"], []),
    ("NDX", ["纳指100", "纳斯达克100", "纳斯达克", "纳指", "NASDAQ", "NDX"],
     ["生物", "科技"]),
    ("DJI", ["道琼斯", "道指", "DJI"], []),
    ("SPX", ["标普500", "S&P500", "SP500"], []),
    # ---------------- A股成长：科创/创业板 ----------------
    ("sh000698", ["科创100", "科创板100"], []),
    ("sh000688", ["科创50", "科创板50"], []),
    ("sz399673", ["创业板50"], []),
    ("sz399006", ["创业板ETF", "创业板指"], []),
    # ---------------- A股宽基（先大数字后小数字，避免"1000"被"100"吞） ----------------
    ("sz399303", ["国证2000", "2000ETF"], ["中证"]),
    ("sh000852", ["中证1000", "1000ETF"], ["成长", "价值", "现金流"]),
    ("sh000906", ["中证800", "800ETF"], ["现金流", "自由"]),
    ("sh000905", ["中证500", "500ETF"],
     ["A500", "成长", "价值", "低波", "现金流", "沪港深", "港股"]),
    ("sh000300", ["沪深300", "300ETF"],
     ["A300", "ESG", "民企", "红利", "沪港深", "成长", "价值",
      "现金流", "非银", "创业"]),
    ("sh000016", ["上证50"], []),
    ("sh000010", ["上证180", "180ETF"], []),
    ("sz399330", ["深证100", "深100"], []),
    # ---------------- 红利/国债（防御） ----------------
    ("sh000922", ["中证红利"],
     ["低波", "质量", "价值", "央企", "国企", "港股", "恒生", "深证",
      "标普", "高股息", "100", "300", "800", "A500", "50"]),
    ("sh000015", ["上证红利", "红利ETF"],
     ["低波", "质量", "价值", "央企", "国企", "港股", "恒生", "深证",
      "标普", "高股息", "中证", "100", "300", "800", "A500", "50"]),
    ("sh000012", ["国债"], []),
    # ---------------- A股行业/主题 ----------------
    ("sz399975", ["证券", "券商"],
     ["保险", "香港", "先锋", "人工智能", "上证", "金融科技"]),
    ("sz399986", ["银行"], ["AH", "优选"]),
    ("sh000819", ["有色"], ["工业", "矿业", "细分", "申万", "国证", "期货"]),
    ("sz399998", ["煤炭"], []),
    ("sz399967", ["军工"], ["龙头"]),
    ("sz399997", ["白酒", "酒ETF"], ["啤酒", "葡萄酒"]),
    ("sz399989", ["医疗"],
     ["港股", "恒生", "香港", "健康", "设备", "器械", "创新", "服务", "保健"]),
    ("sh000933", ["医药"],
     ["港股", "恒生", "沪港深", "科创", "创业", "生物", "创新药", "100",
      "50", "器械", "细分", "300", "健康", "上证"]),
    ("sh000932", ["主要消费", "消费ETF"],
     ["港股", "恒生", "标普", "线上", "在线", "智能", "可选",
      "电子", "汽车", "家电", "品牌"]),
    ("sz399971", ["传媒"], ["游戏", "文娱"]),
    ("sz399808", ["新能源ETF", "中证新能源", "新能源指数"],
     ["科创", "创业", "汽车", "车"]),
]

# 代码级覆盖：短名无指数前缀或短名撞车、只能以基金全称为准核验的标的。
# None = 跟踪标的不在种子指数池（如深证红利/证券公司30/行业主题变体），不关联。
CODE_OVERRIDE = {
    # 红利：短名"红利ETF{公司}"无法区分上证/中证/深证红利
    "510880": "sh000015",   # 华泰柏瑞上证红利
    "159581": "sh000922",   # 万家中证红利
    "159589": "sh000922",   # 广发中证红利
    "515180": "sh000922",   # 易方达中证红利
    "515890": "sh000922",   # 博时中证红利
    "560020": "sh000922",   # 汇添富中证红利
    "159905": None,         # 工银深证红利（深证红利指数不在池）
    "159708": None,         # 西部利得深证红利
    # 证券：短名"证券ETF{公司}"下的非全指证券公司指数
    "159016": None,         # 广发中证证券公司30
    "159692": None,         # 东财中证证券公司30
    "516730": None,         # 浦银中证证券公司30
    "159993": None,         # 鹏华国证证券龙头
    # 银行：中证800银行非中证银行
    "159887": None,         # 富国中证800银行
    # 宽基变体：深证300非沪深300
    "159912": None,         # 汇添富深证300
    # 有色：短名"有色ETF{公司}/有色金属ETF{公司}"下挂多个不同指数
    "159029": None, "159049": None, "159163": None, "512940": None,
    "560290": None, "561830": None,    # 中证有色金属矿业主题
    "159652": None, "516650": None, "560470": None,  # 中证细分有色金属产业主题
    "159880": None,         # 国证有色金属行业
    "159980": None,         # 有色金属期货（商品期货 ETF）
    "512400": None,         # 中证申万有色金属
    "159157": None, "159168": None,    # 中证工业有色金属主题（短名隐藏"工业"）
    # 医疗：全指医疗保健设备与服务，非中证医疗
    "159877": None, "159891": None, "516790": None,
    # 医药：全指/上证/沪深300/细分/健康100 等非中证医药卫生指数
    "159938": None,         # 中证全指医药卫生
    "510660": None,         # 上证医药卫生
    "512010": None,         # 沪深300医药卫生
    "512120": None,         # 中证细分医药
    "515960": None,         # 中证医药健康100策略
    # 消费：消费50/上证消费80/上证主要消费，非中证主要消费
    "159798": None,         # 中证消费50
    "510150": None,         # 上证消费80
    "510630": None,         # 上证主要消费
    # 传媒：中证文娱传媒，非中证传媒
    "516190": None,
    # 新能源：中证内地新能源主题，非中证新能源
    "159752": None, "516270": None,
}


def map_index_by_name(name: str, code: str = "") -> Optional[str]:
    """按 ETF 代码（全称核验覆盖表）+ 名称关键词匹配跟踪指数 code；未命中返回 None。"""
    if not isinstance(name, str):
        return None
    if code in CODE_OVERRIDE:
        return CODE_OVERRIDE[code]
    upper = name.upper()
    for index_code, includes, excludes in KEYWORD_RULES:
        if any(kw.upper() in upper for kw in includes):
            if any(kw.upper() in upper for kw in excludes):
                continue
            return index_code
    return None


def classify_etf_type(index_item: dict) -> str:
    """按跟踪指数市场/类型给出买卖价差阈值分类。"""
    market = index_item.get("market")
    itype = index_item.get("index_type", "")
    if market == "美股":
        return "qdii_us"
    if market == "海外":
        return "qdii_us"
    if market == "港股":
        return "hk_cross"
    if itype == "周期行业型":
        return "cn_sector"
    return "cn_core"


def fetch_etf_spot(universe_by_code: dict) -> Optional[pd.DataFrame]:
    """获取全市场 ETF 快照，筛出跟踪种子指数的标的并计算派生字段。

    返回列：etf_code/etf_name/index_code/price/iopv/premium/bid/ask/spread_bp/
            shares/total_mv/turnover/main_net_inflow/fund_scale_yi/snapshot_date/
            etf_type/market
    """
    import akshare as ak

    df = call_with_retry(lambda: ak.fund_etf_spot_em(), "ETF全市场快照")
    if df is None or df.empty:
        return None

    rows = []
    try:
        from app.config import ETF_INDEX_MAP
    except Exception:  # pragma: no cover
        ETF_INDEX_MAP = {}
    for _, r in df.iterrows():
        code = str(r.get("代码", "")).zfill(6)
        name = str(r.get("名称", ""))
        # 静态映射（全市场ETF跟踪标的反推）优先，未命中降级名称关键词规则
        index_code = ETF_INDEX_MAP.get(code) or map_index_by_name(name, code)
        if not index_code or index_code not in universe_by_code:
            continue
        uitem = universe_by_code[index_code]

        price = to_float(r.get("最新价"))
        iopv = to_float(r.get("IOPV实时估值"))
        discount_pct = to_float(r.get("基金折价率"))   # 负=溢价
        bid = to_float(r.get("买一"))
        ask = to_float(r.get("卖一"))
        shares = to_float(r.get("最新份额"))
        total_mv = to_float(r.get("总市值"))
        turnover = to_float(r.get("成交额"))
        inflow = to_float(r.get("主力净流入-净额"))

        premium = None
        if discount_pct is not None:
            premium = -discount_pct / 100.0
        spread_bp = None
        if bid and ask and bid > 0 and ask >= bid:
            spread_bp = (ask - bid) / bid * 10000.0
        fund_scale_yi = (total_mv / 1e8) if total_mv is not None else None

        snap_date = r.get("数据日期")
        snap_date = pd.to_datetime(snap_date).date() if snap_date is not None and not pd.isna(snap_date) else None

        rows.append({
            "etf_code": code,
            "etf_name": name,
            "index_code": index_code,
            "price": price,
            "iopv": iopv,
            "premium": premium,
            "bid": bid,
            "ask": ask,
            "spread_bp": spread_bp,
            "shares": shares,
            "total_mv": total_mv,
            "turnover": turnover,
            "main_net_inflow": inflow,
            "fund_scale_yi": fund_scale_yi,
            "snapshot_date": snap_date,
            "etf_type": classify_etf_type(uitem),
            "market": uitem.get("market"),
        })

    out = pd.DataFrame(rows)
    log.info("ETF 快照匹配到种子指数标的 %d 只", len(out))
    return out


# ------------------------------------------------------------------
# ETF 历史日线与年化收益（新浪源，东财 hist_em 在本环境不可用时的稳定源）
# ------------------------------------------------------------------

def sina_etf_symbol(code: str) -> str:
    """6 位 ETF 代码 → 新浪行情 symbol：5 开头沪市 sh，1 开头深市 sz。"""
    code = str(code).zfill(6)
    return ("sh" if code[0] == "5" else "sz") + code


def fetch_etf_daily(code: str) -> Optional[pd.DataFrame]:
    """ETF 全历史日线（新浪），返回 date(date)/close(float)，按日期升序。"""
    import akshare as ak

    def _call() -> Optional[pd.DataFrame]:
        df = ak.fund_etf_hist_sina(symbol=sina_etf_symbol(code))
        if df is None or df.empty or "close" not in df.columns:
            return None
        out = pd.DataFrame()
        out["date"] = pd.to_datetime(df["date"]).dt.date
        out["close"] = pd.to_numeric(df["close"], errors="coerce")
        out = out.dropna(subset=["close"]).sort_values("date").reset_index(drop=True)
        return out if not out.empty else None

    return call_with_retry(_call, f"ETF日线 {code}")


def annualized_returns(df: pd.DataFrame) -> dict:
    """按日线收盘价计算近 1/3/5/10 年年化收益（小数）；成立不足年限返回 None。

    df 需含 date / close 列，按日期升序。起点取 <= 目标日的最近交易日，
    若该点比目标日早超过 45 天（数据缺口/基日基点占位行）视为该年限不可用。
    """
    result = {"ret_1y": None, "ret_3y": None, "ret_5y": None, "ret_10y": None}
    if df is None or df.empty or len(df) < 2:
        return result
    work = df.copy()
    work["date"] = pd.to_datetime(work["date"])
    work = work.sort_values("date").reset_index(drop=True)
    last_date = work.iloc[-1]["date"]
    last_close = float(work.iloc[-1]["close"])
    for yrs, key in [(1, "ret_1y"), (3, "ret_3y"), (5, "ret_5y"), (10, "ret_10y")]:
        target = last_date - pd.DateOffset(years=yrs)
        past = work[work["date"] <= target]
        if past.empty:
            continue
        anchor = past.iloc[-1]
        if (target - anchor["date"]).days > 45:
            continue
        p0 = float(anchor["close"])
        if p0 <= 0:
            continue
        result[key] = round((last_close / p0) ** (1.0 / yrs) - 1.0, 4)
    return result
