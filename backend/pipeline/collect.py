# -*- coding: utf-8 -*-
"""每日原始数据采集：指数日线/估值/成分股、ETF 快照、宏观 → 落库。

采集与评分分离（读写分离）：本脚本只写原始表，评分由 scoring.engine 负责。
"""
from __future__ import annotations
import logging
import socket
from datetime import date

import pandas as pd
from sqlalchemy import select, func

# 全局 socket 默认超时：覆盖不走 requests 的原始 socket（connect/recv 30s）。
# 注意：requests 用 timeout=None（默认）时会显式 settimeout(None) 覆盖此默认值，
# 所以光靠它拦不住 akshare 内部的 requests 挂死，下面再对 requests 打补丁。
socket.setdefaulttimeout(30)

# 给所有 requests 调用注入默认超时（连接 15s / 读取 30s，读取超时按每次 recv 分块计）。
# akshare 内部大量调用不传 timeout，一旦对端丢包会永久挂起（曾导致本地采集卡死一天、
# CI 两次 3 小时超时）。显式传了 timeout 的调用保持原值。在任何线程都生效。
import requests as _requests

_ORIG_HTTP_SEND = _requests.adapters.HTTPAdapter.send


def _send_with_default_timeout(self, request, timeout=None, **kwargs):
    if timeout is None:
        timeout = (15, 30)
    return _ORIG_HTTP_SEND(self, request, timeout=timeout, **kwargs)


_requests.adapters.HTTPAdapter.send = _send_with_default_timeout

from app.config import INDEX_UNIVERSE, UNIVERSE_BY_CODE, methodology_override
from app.database import SessionLocal, init_db
from app import models as M
from app import performance as PF
from .adapters import akshare_index as AIDX
from .adapters import akshare_etf as AETF
from .adapters import akshare_component as ACMP
from .adapters import akshare_macro as AMAC
from .adapters import akshare_methodology as AMETH

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s | %(message)s")
log = logging.getLogger("etf.collect")


# ---------------------------------------------------------------- 写入工具
def _bulk_insert_new(session, model, records, existing_keys, key_fn):
    """仅插入自然键不存在的记录（批量）。existing_keys 为已存在键集合。"""
    new_recs = [r for r in records if key_fn(r) not in existing_keys]
    if new_recs:
        session.bulk_insert_mappings(model, new_recs)
    return len(new_recs)


def seed_index_info(session) -> None:
    today = date.today()
    for item in INDEX_UNIVERSE:
        obj = session.get(M.IndexInfo, item["code"])
        if obj is None:
            session.add(M.IndexInfo(
                index_code=item["code"], index_name=item["name"],
                index_type=item["type"], market=item["market"],
                asset_class=item.get("asset_class", "risk"), update_date=today,
            ))
        else:
            obj.index_name = item["name"]
            obj.index_type = item["type"]
            obj.market = item["market"]
            obj.asset_class = item.get("asset_class", "risk")
            obj.update_date = today
    session.commit()


def collect_index_bars(session, item: dict) -> pd.DataFrame | None:
    bars = AIDX.fetch_index_daily(item)
    if bars is None or bars.empty:
        log.warning("指数 %s 日线获取失败", item["code"])
        return None
    existing = set(session.execute(
        select(M.IndexDailyBar.trade_date).where(M.IndexDailyBar.index_code == item["code"])
    ).scalars().all())
    records = [{
        "index_code": item["code"], "trade_date": row.date,
        "open": row.open, "high": row.high, "low": row.low,
        "close": row.close, "volume": row.volume,
    } for row in bars.itertuples()]
    n = _bulk_insert_new(session, M.IndexDailyBar, records, existing,
                         key_fn=lambda r: r["trade_date"])
    session.commit()
    log.info("指数 %s 日线：新增 %d 行（总 %d）", item["code"], n, len(bars))
    return bars


def backfill_index_bars(session) -> None:
    """中证指数长窗口截断回填：库内历史不足 ~15 年的 A 股指数，探测 2008 年起的
    分窗口日线，若存在更早数据则全量分段补齐（新指数探测为空自动跳过）。"""
    from datetime import timedelta
    from .adapters.akshare_methodology import csindex_code

    BACKFILL_START_YEAR = 2008
    for item in INDEX_UNIVERSE:
        if item.get("market") != "A股":
            continue
        code = item["code"]
        mn, mx = (session.query(func.min(M.IndexDailyBar.trade_date),
                                func.max(M.IndexDailyBar.trade_date))
                  .filter_by(index_code=code).one())
        if mn is None or mx is None:
            continue
        if (mx - mn).days > 365 * 15:
            continue
        cs = item.get("csindex_code") or csindex_code(code)
        if not cs:
            continue
        probe_end = mn - timedelta(days=30)
        if probe_end.year < BACKFILL_START_YEAR:
            continue
        probe = AIDX.fetch_csindex_window(str(cs), code,
                                         date(BACKFILL_START_YEAR, 1, 1), probe_end)
        if probe is None or probe.empty or not (probe["date"] < mn).any():
            continue
        full = AIDX.fetch_csindex_windows(str(cs), code,
                                          BACKFILL_START_YEAR, date.today().year)
        if full is None or full.empty:
            continue
        existing = set(session.execute(
            select(M.IndexDailyBar.trade_date).where(M.IndexDailyBar.index_code == code)
        ).scalars().all())
        records = [{
            "index_code": code, "trade_date": row.date,
            "open": row.open, "high": row.high, "low": row.low,
            "close": row.close, "volume": row.volume,
        } for row in full.itertuples() if row.date not in existing]
        if records:
            session.bulk_insert_mappings(M.IndexDailyBar, records)
            session.commit()
            log.info("指数 %s 长历史回填 %d 行（已补至 %s）",
                     code, len(records), min(r["trade_date"] for r in records))


def collect_index_returns(session) -> None:
    """由指数日线计算近 1/3/5/10 年年化收益率，落 index_info（成立不足年限置空）；
    库内不足年限时，用配置 ann_proxy（美股上市长历史 ETF）补齐。"""
    n = 0
    n_proxy = 0
    for item in INDEX_UNIVERSE:
        code = item["code"]
        rows = (session.query(M.IndexDailyBar.trade_date, M.IndexDailyBar.close)
                .filter_by(index_code=code)
                .order_by(M.IndexDailyBar.trade_date).all())
        obj = session.get(M.IndexInfo, code)
        if obj is None:
            continue
        if len(rows) >= 2:
            rets = AETF.annualized_returns(pd.DataFrame(rows, columns=["date", "close"]))
            obj.ret_1y, obj.ret_3y = rets["ret_1y"], rets["ret_3y"]
            obj.ret_5y, obj.ret_10y = rets["ret_5y"], rets["ret_10y"]
            n += 1
        proxy = item.get("ann_proxy")
        missing = [k for k in ("ret_1y", "ret_3y", "ret_5y", "ret_10y")
                   if getattr(obj, k) is None]
        if proxy and missing:
            pdf = AIDX.fetch_us_etf_daily(str(proxy))
            if pdf is not None and len(pdf) >= 2:
                prets = AETF.annualized_returns(pdf.rename(columns={"date": "date"}))
                filled = []
                for k in ("ret_1y", "ret_3y", "ret_5y", "ret_10y"):
                    if getattr(obj, k) is None and prets.get(k) is not None:
                        setattr(obj, k, prets[k])
                        filled.append(k)
                if filled:
                    n_proxy += 1
                    log.info("指数 %s 长年年化由代理 ETF %s 补齐：%s",
                             code, proxy, ",".join(filled))
    session.commit()
    log.info("指数年化收益率计算 %d 只（其中代理 ETF 补齐 %d 只）", n, n_proxy)


def _collect_legu_valuation(session, item: dict) -> bool:
    """乐咕官方月频 PE/PB（免费源仅覆盖 12 只宽基），增量插入全历史。"""
    lg = item.get("lg_name")
    if not lg:
        return False
    pe_df = AIDX.fetch_index_pe(lg)
    pb_df = AIDX.fetch_index_pb(lg)
    if pe_df is None and pb_df is None:
        log.warning("指数 %s 乐咕估值获取失败", item["code"])
        return False
    merged = pd.DataFrame()
    if pe_df is not None:
        merged = pe_df
    if pb_df is not None:
        merged = pb_df if merged.empty else merged.merge(pb_df, on="date", how="outer")
    merged = merged.sort_values("date")

    existing = set(session.execute(
        select(M.IndexValuationBar.trade_date).where(M.IndexValuationBar.index_code == item["code"])
    ).scalars().all())
    records = [{
        "index_code": item["code"], "trade_date": r.date,
        "pe": getattr(r, "pe", None) if "pe" in merged.columns else None,
        "pb": getattr(r, "pb", None) if "pb" in merged.columns else None,
        "dividend_yield": None, "source": "legu",
    } for r in merged.itertuples()]
    n = _bulk_insert_new(session, M.IndexValuationBar, records, existing,
                         key_fn=lambda r: r["trade_date"])
    session.commit()
    if n:
        log.info("指数 %s 乐咕估值：新增 %d 行", item["code"], n)
    return True


def _latest_components(session, code: str):
    """该指数最新一期成分股 → [(裸代码, 权重百分数)]。"""
    latest = session.query(func.max(M.IndexComponents.update_date)).filter_by(
        index_code=code).scalar()
    if not latest:
        return []
    rows = (session.query(M.IndexComponents.component_code, M.IndexComponents.weight)
            .filter_by(index_code=code, update_date=latest)
            .order_by(M.IndexComponents.rank_in_index).all())
    return [(c, float(w or 0.0)) for c, w in rows]


def _upsert_derived_valuation(session, code: str, merged: dict):
    """估值行按 (指数,日期) upsert。

    - 乐咕(legu)行受保护：同日只补股息率，PE/PB 不覆盖；
    - synth/csindex 行整行更新；merged 中已消失的 synth/csindex 日期清理。
    """
    existing = {r.trade_date: r for r in session.query(M.IndexValuationBar).filter(
        M.IndexValuationBar.index_code == code).all()}
    n_new = 0
    for d, v in merged.items():
        row = existing.get(d)
        if row is None:
            session.add(M.IndexValuationBar(
                index_code=code, trade_date=d, pe=v.get("pe"), pb=v.get("pb"),
                dividend_yield=v.get("dy"), source=v.get("source", "synth")))
            n_new += 1
        elif row.source == "legu":
            if v.get("dy") is not None:
                row.dividend_yield = v["dy"]
        else:
            row.pe, row.pb = v.get("pe"), v.get("pb")
            if v.get("dy") is not None:
                row.dividend_yield = v["dy"]
            row.source = v.get("source", "synth")
    stale = [r for d, r in existing.items()
             if d not in merged and r.source in ("synth", "csindex")]
    for r in stale:
        session.delete(r)
    session.commit()
    return n_new, len(stale)


def _csindex_overlay(session, code: str, item: dict):
    """乐咕宽基叠加中证官网近 20 日 PE-TTM/股息率（股息率分位随每日采集积累）。"""
    cs_code = item.get("csindex_code")
    if not cs_code:
        from .adapters.akshare_methodology import csindex_code
        cs_code = csindex_code(code)
    if not cs_code:
        return
    off = AIDX.fetch_csindex_valuation(cs_code)
    if off is None:
        return
    merged = {}
    for r in off.itertuples():
        merged[r.date] = {
            "pe": float(r.pe) if pd.notna(r.pe) else None,
            "pb": None,
            "dy": float(r.dividend_yield) if pd.notna(r.dividend_yield) else None,
            "source": "csindex"}
    _upsert_derived_valuation(session, code, merged)
    log.info("指数 %s 官网股息率叠加：%d 行", code, len(merged))


def collect_index_valuations(session) -> None:
    """指数估值三源融合采集：
    1) 乐咕官方月频（配置 lg_name 的宽基，全历史精确值）；
    2) 其余 A 股指数：前十大成分剔亏加权调和合成近一年日频 PE/PB（source=synth）；
    3) 中证官网指标文件（近 20 交易日 PE-TTM/股息率）覆盖合成当日值（source=csindex），
       官方历史窗口随每日采集持续积累，未来可直接支撑股息率分位。
    """
    session.query(M.IndexValuationBar).filter(
        M.IndexValuationBar.source.is_(None)).update(
        {M.IndexValuationBar.source: "legu"}, synchronize_session=False)
    session.commit()

    n_legu = n_syn = n_csi = 0
    for item in INDEX_UNIVERSE:
        code = item["code"]
        if item.get("lg_name"):
            if _collect_legu_valuation(session, item):
                n_legu += 1
            _csindex_overlay(session, code, item)
            continue
        if item.get("market") != "A股":
            continue
        comps = _latest_components(session, code)
        syn = ACMP.synth_index_valuation(comps) if comps else None
        cs_code = item.get("csindex_code")
        if not cs_code:
            from .adapters.akshare_methodology import csindex_code
            cs_code = csindex_code(code)
        off = AIDX.fetch_csindex_valuation(cs_code) if cs_code else None
        if syn is None and off is None:
            log.warning("指数 %s 估值缺失：无成分股且官网指标文件不可用", code)
            continue

        merged: dict = {}
        if syn is not None:
            max_off = off["date"].max() if off is not None else None
            for r in syn.itertuples():
                # 官网文件存在时，晚于官网最新日期的合成 PE 不可信（未校准），仅保留合成 PB
                pe_v = float(r.pe) if pd.notna(r.pe) else None
                if max_off is not None and pe_v is not None and r.date > max_off:
                    pe_v = None
                merged[r.date] = {
                    "pe": pe_v,
                    "pb": float(r.pb) if pd.notna(r.pb) else None,
                    "dy": None, "source": "synth"}
        if off is not None:
            for r in off.itertuples():
                v = merged.get(r.date) or {"pe": None, "pb": None, "dy": None}
                if pd.notna(r.pe):
                    v["pe"] = float(r.pe)
                if pd.notna(r.dividend_yield):
                    v["dy"] = float(r.dividend_yield)
                v["source"] = "csindex"
                merged[r.date] = v
            n_csi += 1
        n_new, n_del = _upsert_derived_valuation(session, code, merged)
        n_syn += 1
        log.info("指数 %s 派生估值：%d 行（新增 %d），成分 %d 只%s",
                 code, len(merged), n_new, len(comps),
                 "，官网校准" if off is not None else "")
    log.info("指数估值采集完成：乐咕 %d 只、成分合成 %d 只（含官网校准 %d 只）",
             n_legu, n_syn, n_csi)


def _components_from_etfs(session, item: dict, top_n: int = 10):
    """兜底：取跟踪该指数规模最大的 ETF 季报前十大重仓（A 股/海外官网失败时）。"""
    code = item["code"]
    etfs = (session.query(M.EtfInfo.etf_code)
            .filter_by(index_code=code)
            .order_by(M.EtfInfo.fund_scale.desc())
            .limit(5).all())
    for (etf_code,) in etfs:
        df = ACMP._fetch_fund_holdings(code, etf_code, top_n)
        if df is not None and not df.empty:
            log.info("指数 %s 成分由 ETF %s 季报重仓兜底", code, etf_code)
            return df
    return None


def collect_components(session, item: dict, today: date) -> None:
    comp = ACMP.fetch_components(item, top_n=10)
    if comp is None or comp.empty:
        comp = _components_from_etfs(session, item, top_n=10)
    if comp is None or comp.empty:
        log.info("指数 %s 成分股不可用（海外/接口失败）", item["code"])
        return
    try:
        session.query(M.IndexComponents).filter_by(
            index_code=item["code"], update_date=today).delete()
        records = [{
            "index_code": item["code"], "component_code": r.component_code,
            "component_name": r.component_name, "weight": float(r.weight),
            "rank_in_index": int(r.rank_in_index), "update_date": today,
            "pe_percentile": None, "return_20d": None, "is_loss": None,
        } for r in comp.itertuples()]
        session.bulk_insert_mappings(M.IndexComponents, records)
        session.commit()
        log.info("指数 %s 前 %d 大成分股已落库", item["code"], len(records))
    except Exception as e:  # noqa: BLE001
        session.rollback()
        log.error("指数 %s 成分股落库失败: %s", item["code"], e)


def collect_etf_spot(session, today: date) -> pd.DataFrame | None:
    spot = AETF.fetch_etf_spot(UNIVERSE_BY_CODE)
    if spot is None or spot.empty:
        log.warning("ETF 快照获取失败")
        return None
    # 快照按数据所属交易日先删后插（跨午夜运行时数据日期可能是上一交易日）
    snap_dates = {r.snapshot_date or today for r in spot.itertuples()}
    (session.query(M.EtfSpotSnapshot)
     .filter(M.EtfSpotSnapshot.snapshot_date.in_(snap_dates))
     .delete(synchronize_session=False))
    snap_records = [{
        "snapshot_date": r.snapshot_date or today, "etf_code": r.etf_code,
        "etf_name": r.etf_name, "price": r.price, "iopv": r.iopv,
        "premium": r.premium, "bid": r.bid, "ask": r.ask,
        "spread_bp": r.spread_bp, "shares": r.shares, "total_mv": r.total_mv,
        "turnover": r.turnover, "main_net_inflow": r.main_net_inflow,
    } for r in spot.itertuples()]
    session.bulk_insert_mappings(M.EtfSpotSnapshot, snap_records)

    # etf_info  upsert
    existing_codes = set(session.execute(select(M.EtfInfo.etf_code)).scalars().all())
    info_records = []
    for r in spot.itertuples():
        if r.etf_code in existing_codes:
            obj = session.get(M.EtfInfo, r.etf_code)
            if obj is not None:
                obj.fund_scale = r.fund_scale_yi
                obj.etf_type = r.etf_type
                obj.market = r.market
                obj.index_code = r.index_code
            continue
        info_records.append({
            "etf_code": r.etf_code, "etf_name": r.etf_name,
            "index_code": r.index_code, "fund_scale": r.fund_scale_yi,
            "list_date": None, "fee_rate": None,
            "etf_type": r.etf_type, "market": r.market,
        })
    if info_records:
        session.bulk_insert_mappings(M.EtfInfo, info_records)

    # 清理失效映射：本次全市场快照未命中的 ETF（已不跟踪种子指数，如旧规则误关联的
    # 恒生医药/恒生创新药等）从 etf_info 移除，避免历史资金流聚合按旧 index_code
    # 串入错误指数（features.load_etf_history），以及搜索/详情残留误伤关联
    spot_codes = {r.etf_code for r in spot.itertuples()}
    stale_rows = (session.query(M.EtfInfo)
                  .filter(~M.EtfInfo.etf_code.in_(spot_codes)).all())
    for obj in stale_rows:
        session.delete(obj)

    session.commit()
    log.info("ETF 快照落库 %d 只（新增 info %d，清理失效 info %d）",
             len(snap_records), len(info_records), len(stale_rows))
    return spot


def collect_methodology(session) -> None:
    """填充指数编制方案（静态配置优先，其次中证官网；中证方案已抓取则不重复请求）。

    成分数量（cons_number）basic-info 接口恒为 null，改由月度权重文件回填，
    已落库后自动跳过，不重复下载。
    """
    n = 0
    n_cons = 0
    for item in INDEX_UNIVERSE:
        obj = session.get(M.IndexInfo, item["code"])
        if obj is None:
            continue
        if not item.get("methodology") and obj.methodology:
            pass  # 中证/国证官网方案已落库，避免每日重复请求 basic-info
        else:
            data = AMETH.fetch_methodology(item)
            if data:
                for k, v in data.items():
                    if v is not None:
                        setattr(obj, k, v)
                n += 1
        # 大白话覆盖表优先级最高：官网套话一律替换为手工改写版
        override_text = methodology_override(item["code"])
        if override_text:
            obj.methodology = override_text
        if obj.cons_number is None and not item.get("cni_code"):
            cs = item.get("csindex_code")
            if not cs:
                cs = csindex_code_safe(item["code"])
            if cs:
                cons = AMETH.fetch_csindex_cons_number(str(cs))
                if cons:
                    obj.cons_number = cons
                    n_cons += 1
        session.commit()
    log.info("编制方案填充/更新 %d 只指数，成分数量回填 %d 只", n, n_cons)


def csindex_code_safe(code: str):
    from .adapters.akshare_methodology import csindex_code
    try:
        return csindex_code(code)
    except Exception:  # noqa: BLE001
        return None


def collect_component_quotes(session) -> None:
    """成分股行情/估值回填最新一期成分记录。

    - 价格/涨跌幅：腾讯批量行情（日频）；
    - PE 一律取百度股市通 PE-TTM 当日值（序列末值，含亏损负值），美股无免费
      TTM 序列时退回腾讯字段；亏损置 is_loss=True，PE 列保留负值；
    - PE 分位：当前亏损或近一年发生盈亏翻转 → 置空（跨周期不可比）；
    - PB/PB 分位：周期股亏损期 PE 失效时的替代估值锚（百度市净率序列）。
    """
    from sqlalchemy import tuple_
    latest = (session.query(M.IndexComponents.index_code,
                            func.max(M.IndexComponents.update_date))
              .group_by(M.IndexComponents.index_code).all())
    if not latest:
        return
    rows = (session.query(M.IndexComponents)
            .filter(tuple_(M.IndexComponents.index_code,
                           M.IndexComponents.update_date).in_(latest)).all())
    codes = list({r.component_code for r in rows})
    quotes = ACMP.fetch_component_quotes(codes)
    # 价格历史仅补采仍缺价格分位的个股（避免每日重复请求 ~600 只触发限流）
    need_hist = sorted({
        s for r in rows
        if (s := ACMP._tencent_symbol(r.component_code)) and r.price_pctile_1y is None
    })
    history = ACMP.fetch_component_history(need_hist) if need_hist else {}
    # PE(TTM)/PB 序列每日刷新（当日 PE 随价格变动，亏损翻转需及时识别）；美股跳过
    val_syms = sorted({
        s for r in rows
        if (s := ACMP._tencent_symbol(r.component_code)) and not s.startswith("us")
    })
    valuation = ACMP.fetch_component_valuation(val_syms) if val_syms else {}
    n_chg = n_pe = n_price = n_pp = n_pep = n_pb = n_loss = 0
    for r in rows:
        sym = ACMP._tencent_symbol(r.component_code)
        q = quotes.get(sym) if sym else None
        if not q:
            continue
        price, chg, pe_tencent = q
        if price is not None:
            r.price = price
            n_price += 1
        if chg is not None:
            r.day_change = chg
            n_chg += 1
        h = history.get(sym) or {}
        closes = h.get("closes")
        pp = None
        if closes:
            pp = ACMP._percentile_rank(closes, closes[-1])
            if pp is not None:
                r.price_pctile_1y = pp
                n_pp += 1

        v = valuation.get(sym) or {}
        pe_hist, pb_hist = v.get("pe_hist"), v.get("pb_hist")
        # PE 当日值：A/港股用百度 TTM；美股（无百度）用腾讯字段
        pe_cur = pe_hist[-1] if pe_hist else pe_tencent
        if pe_cur is not None:
            r.pe = pe_cur
            n_pe += 1
            r.is_loss = pe_cur < 0
            if pe_cur < 0:
                n_loss += 1
        if pe_hist:
            pep = ACMP.valuation_percentile(pe_hist, pe_cur)
        elif sym.startswith("us") and pe_tencent is not None and pe_tencent > 0 and pp is not None:
            # 仅美股无免费 PE 历史：一年内 EPS 视为不变，PE 与价格成正比，
            # 分位同价格分位（近似，且仅盈利时有效）；A/港股百度失败时宁缺毋滥
            pep = pp
        else:
            pep = None
        # 翻转/亏损时必须清空旧分位，避免残留失真值
        r.pe_pctile_1y = pep
        if pep is not None:
            n_pep += 1
        if pb_hist:
            r.pb = pb_hist[-1]
            pbp = ACMP._percentile_rank(pb_hist, pb_hist[-1])
            if pbp is not None:
                r.pb_pctile_1y = pbp
                n_pb += 1
    session.commit()
    log.info("成分股落库：价格 %d、涨跌幅 %d、PE(TTM) %d（其中亏损 %d）、价格分位 %d、"
             "PE分位 %d、PB分位 %d（共 %d 行）",
             n_price, n_chg, n_pe, n_loss, n_pp, n_pep, n_pb, len(rows))


def _increment_stock_bars(session, sym: str, existing) -> bool:
    """单只成分股日线增量入库，返回是否有可用数据。

    首次：全量拉取；已有：拉最近一段检测前复权基准是否变动（重叠日收盘价
    偏差 >0.5% 即除权除息导致复权价整体重算），变动则删库重建，否则仅追加新交易日。
    """
    Bar = M.ComponentDailyBar
    if not existing:
        df = ACMP.fetch_stock_daily(sym)
        if df is None or df.empty:
            return False
        session.bulk_insert_mappings(Bar, [
            {"stock_code": sym, "trade_date": pd.Timestamp(d).date(), "close": float(c)}
            for d, c in zip(df["date"], df["close"]) if pd.notna(c)])
        return True

    max_d = existing[-1][0]
    if sym.startswith("us"):
        inc = ACMP.fetch_stock_daily(sym)
    else:
        from datetime import timedelta
        seg = ACMP._tencent_kline_segment(
            sym, (max_d - timedelta(days=430)).strftime("%Y-%m-%d"),
            date.today().strftime("%Y-%m-%d"))
        if seg is None:
            raise RuntimeError(f"腾讯日K增量请求失败（疑似限流）: {sym}")
        inc = pd.DataFrame(seg, columns=["date", "close"])
        if not inc.empty:
            inc["date"] = pd.to_datetime(inc["date"])
    if inc is None or inc.empty:
        return True

    old_map = {d: float(c) for d, c in existing}
    overlap = inc[inc["date"].dt.date.isin(old_map)].tail(10)
    rebuilt = False
    for d, c in zip(overlap["date"], overlap["close"]):
        old = old_map.get(d.date())
        if old and abs(float(c) - old) / old > 0.005:
            rebuilt = True
            break
    if rebuilt:
        df = ACMP.fetch_stock_daily(sym)
        if df is None or df.empty:
            return True
        session.query(Bar).filter_by(stock_code=sym).delete()
        session.bulk_insert_mappings(Bar, [
            {"stock_code": sym, "trade_date": pd.Timestamp(d).date(), "close": float(c)}
            for d, c in zip(df["date"], df["close"]) if pd.notna(c)])
        log.info("成分股 %s 复权基准变动，日线重建 %d 行", sym, len(df))
        return True

    new_rows = inc[inc["date"].dt.date > max_d]
    if not new_rows.empty:
        session.bulk_insert_mappings(Bar, [
            {"stock_code": sym, "trade_date": pd.Timestamp(d).date(), "close": float(c)}
            for d, c in zip(new_rows["date"], new_rows["close"]) if pd.notna(c)])
    return True


def collect_component_performance(session, only_missing: bool = False, limit: int | None = None) -> None:
    """成分股近 1~10 年年化收益率 + 价格分位。

    个股复权日线落 component_daily_bar（首次全量、每日增量、除权重建），
    再由库内序列算多周期统计，写入最新一期 index_components.performance(JSON)。
    同一股票被多指数共享受归一化代码（_tencent_symbol）复用同一份日线。

    only_missing：仅处理尚无任何日线的成分股（分批回填用）；
    limit：最多处理多少只（分批用）。
    """
    from app.performance import multi_horizon_stats
    import signal
    import time

    class StockTimeout(Exception):
        pass

    def _on_timeout(signum, frame):  # noqa: ANN001
        raise StockTimeout()

    latest_date = session.query(func.max(M.IndexComponents.update_date)).scalar()
    if not latest_date:
        return
    comp_rows = session.query(M.IndexComponents).filter_by(update_date=latest_date).all()
    sym_map: dict = {}
    for r in comp_rows:
        sym = ACMP._tencent_symbol(str(r.component_code))
        if sym:
            sym_map.setdefault(sym, []).append(r)

    n_perf = n_timeout = n_fail_streak = 0
    if only_missing:
        have = {x[0] for x in session.query(M.ComponentDailyBar.stock_code).distinct()}

        def _tried_empty(targets):
            return all((r.performance is not None and len(r.performance) == 0) for r in targets)

        sym_map = {k: v for k, v in sym_map.items() if k not in have and not _tried_empty(v)}
    total = len(sym_map)
    signal.signal(signal.SIGALRM, _on_timeout)
    aborted = False
    for i, (sym, targets) in enumerate(sym_map.items(), 1):
        if limit is not None and i > limit:
            break
        signal.alarm(90)  # 单只 90s 硬上限（akshare 内部请求无超时可能永久挂起）
        try:
            existing = (session.query(M.ComponentDailyBar.trade_date, M.ComponentDailyBar.close)
                        .filter_by(stock_code=sym)
                        .order_by(M.ComponentDailyBar.trade_date).all())
            ok = _increment_stock_bars(session, sym, existing)
            session.commit()
            if not ok:
                for r in targets:  # 标记已尝试但无行情（粉单/退市），避免后续重复抓取
                    r.performance = []
                session.commit()
                n_fail_streak = 0
                continue
            rows = (session.query(M.ComponentDailyBar.trade_date, M.ComponentDailyBar.close)
                    .filter_by(stock_code=sym)
                    .order_by(M.ComponentDailyBar.trade_date).all())
            horizons = multi_horizon_stats(rows)
            payload = [{
                "years": h["years"],
                "annual_return": h["annual_return"],
                "price_pctile": h["price_pctile"],
                "samples": h["samples"],
            } for h in horizons]
            for r in targets:
                r.performance = payload
            n_perf += 1
            n_fail_streak = 0
            session.commit()
        except StockTimeout:
            session.rollback()
            n_timeout += 1
            n_fail_streak += 1
            log.warning("成分股 %s 抓取超过 90s，跳过", sym)
        except Exception as e:  # noqa: BLE001
            session.rollback()
            n_fail_streak += 1
            log.warning("成分股 %s 回测采集失败: %s", sym, e)
        finally:
            signal.alarm(0)
        if n_fail_streak and n_fail_streak % 10 == 0:
            log.warning("连续 %d 只抓取失败，冷却 60s（疑似限流）", n_fail_streak)
            time.sleep(60)
            if n_fail_streak >= 40:
                log.warning("连续失败过多，本批提前终止，剩余下次续跑")
                aborted = True
                break
        if i % 50 == 0:
            log.info("成分股回测进度 %d/%d（成功 %d，超时 %d）", i, total, n_perf, n_timeout)
    log.info("成分股日线/回测完成：回测写入 %d/%d 只，超时跳过 %d 只%s",
             n_perf, total, n_timeout, "（提前终止）" if aborted else "")


def collect_etf_returns(session, today: date) -> None:
    """ETF 历史日线（新浪源）+ 近 1/3/5/10 年年化收益。

    首次/新上市 ETF 拉全量日线落 etf_daily_bar；此后每日仅用当日快照收盘价
    追加一行（无额外网络请求），年化由库内日线序列计算，成立不足年限置空。
    """
    snap_date = session.query(func.max(M.EtfSpotSnapshot.snapshot_date)).scalar() or today
    spot = {s.etf_code: s.price for s in
            session.query(M.EtfSpotSnapshot).filter_by(snapshot_date=snap_date).all()}
    infos = session.query(M.EtfInfo).all()
    fetched = 0
    for info in infos:
        code = info.etf_code
        has = session.query(M.EtfDailyBar.id).filter_by(etf_code=code).first()
        if not has:
            bars = AETF.fetch_etf_daily(code)
            if bars is not None and not bars.empty:
                recs = [{"etf_code": code, "trade_date": r.date, "close": float(r.close)}
                        for r in bars.itertuples()]
                session.bulk_insert_mappings(M.EtfDailyBar, recs)
                session.commit()
                fetched += 1
        price = spot.get(code)
        if price:
            exists = session.query(M.EtfDailyBar.id).filter_by(
                etf_code=code, trade_date=snap_date).first()
            if not exists:
                session.add(M.EtfDailyBar(etf_code=code, trade_date=snap_date,
                                          close=float(price)))
                session.commit()
        rows = (session.query(M.EtfDailyBar.trade_date, M.EtfDailyBar.close)
                .filter_by(etf_code=code).order_by(M.EtfDailyBar.trade_date).all())
        horizons = PF.etf_performance_horizons(session, code, etf_rows=rows)
        if horizons:
            hv = {h["years"]: h["annual_return"] for h in horizons}
            info.ret_1y, info.ret_3y = hv[1], hv[3]
            info.ret_5y, info.ret_10y = hv[5], hv[10]
    session.commit()
    log.info("ETF 年化：首次拉取日线 %d 只，年化计算 %d 只", fetched, len(infos))


def collect_macro(session, today: date, bars_by_code: dict) -> None:
    bonds = AMAC.fetch_bond_rates()
    fx = AMAC.fetch_fx_usd()
    qvix = AMAC.fetch_qvix()

    cn10 = us10 = fx_val = qvix_val = None
    if bonds is not None and not bonds.empty:
        last = bonds.iloc[-1]
        cn10 = None if pd.isna(last.cn_10y) else float(last.cn_10y)
        us10 = None if pd.isna(last.us_10y) else float(last.us_10y)
    if fx is not None and not fx.empty:
        fx_val = float(fx.iloc[-1].fx)
        if (today - fx.iloc[-1].date).days > 30:
            log.warning("汇率数据停更于 %s，宏观汇率子项将按失效处理", fx.iloc[-1].date)
    if qvix is not None and not qvix.empty:
        qvix_val = float(qvix.iloc[-1].qvix)

    hk_vol = us_vol = None
    hsi = bars_by_code.get("HSI")
    spx = bars_by_code.get("SPX")
    if hsi is not None:
        hk_vol = _annualized_vol_20d(hsi)
    if spx is not None:
        us_vol = _annualized_vol_20d(spx)

    obj = session.query(M.MacroDaily).filter_by(trade_date=today).one_or_none()
    if obj is None:
        obj = M.MacroDaily(trade_date=today)
        session.add(obj)
    obj.cn_10y, obj.us_10y, obj.fx_usd_cny = cn10, us10, fx_val
    obj.qvix, obj.hk_vol_20d, obj.us_vol_20d = qvix_val, hk_vol, us_vol
    session.commit()
    log.info("宏观落库：CN10Y=%s US10Y=%s FX=%s QVIX=%s HKvol=%s USvol=%s",
             cn10, us10, fx_val, qvix_val, hk_vol, us_vol)


def _annualized_vol_20d(bars: pd.DataFrame) -> float | None:
    if bars is None or len(bars) < 21:
        return None
    closes = bars["close"].astype(float).tail(21)
    rets = closes.pct_change().dropna()
    if rets.empty:
        return None
    return float(rets.std() * (252 ** 0.5) * 100.0)


def run_collect(today: date | None = None) -> None:
    init_db()
    today = today or date.today()
    session = SessionLocal()
    try:
        seed_index_info(session)
        collect_methodology(session)
        # ETF 快照先行：成分股采集在官网失败时用跟踪 ETF 季报重仓兜底，依赖最新映射
        collect_etf_spot(session, today)
        bars_by_code = {}
        for item in INDEX_UNIVERSE:
            bars = collect_index_bars(session, item)
            if bars is not None:
                bars_by_code[item["code"]] = bars
            collect_components(session, item, today)
        backfill_index_bars(session)
        collect_index_returns(session)
        collect_component_quotes(session)
        collect_component_performance(session)
        collect_index_valuations(session)
        collect_etf_returns(session, today)
        collect_macro(session, today, bars_by_code)
        log.info("===== 原始数据采集完成 =====")
    finally:
        session.close()


if __name__ == "__main__":
    run_collect()
