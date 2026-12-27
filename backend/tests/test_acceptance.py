# -*- coding: utf-8 -*-
"""ETF 智能评分系统 v5.4.2 · 验收测试用例 TC-01 ~ TC-12。

运行方式（在 backend/ 目录）：
    /usr/bin/python3 -m pytest tests/ -v

其中纯规则用例（TC-02/03/04/05/06/10/12）不依赖数据库；
依赖落库结果的用例（TC-01/04/07/08/09）在未跑管道时自动 skip。
"""
import pytest

from app.config import CFG
from scoring.common import Indicator, aggregate_dimension, cross_rank_score, clamp
from scoring.strategy import assign_quadrant, apply_health_lock
from scoring.health import check_health
from scoring.etf_quality import circuit_breaker, score_etf_quality, _spread_score
from scoring.macro import score_macro
from scoring.discovery import fund_flow_trigger


# ---------------------------------------------------------------------------
# TC-01 综合评分范围：所有指数 / ETF 分数必须落在 0~100
# ---------------------------------------------------------------------------
def test_tc01_score_range(db):
    from app import models as M
    idx = db.query(M.IndexScoreDaily).all()
    etfs = db.query(M.EtfScoreDaily).all()
    assert len(idx) > 0
    for r in idx:
        assert r.total_score is not None
        assert 0 <= float(r.total_score) <= 100
        for col in (r.vertical_score, r.horizontal_score, r.valuation_score,
                    r.tech_score, r.fund_score, r.macro_score):
            if col is not None:
                assert 0 <= float(col) <= 100
        assert 0 <= float(r.certainty_factor) <= 1
    assert len(etfs) > 0
    for r in etfs:
        assert r.etf_total_score is not None
        assert 0 <= float(r.etf_total_score) <= 100
        assert 0 <= float(r.fund_quality_score) <= 100


# ---------------------------------------------------------------------------
# TC-02 策略分型：综合分≥65 且 确定性≥0.7 → 右侧进攻（四象限边界）
# ---------------------------------------------------------------------------
def test_tc02_quadrant_thresholds():
    s_th = CFG["strategy"]["score_threshold"]
    c_th = CFG["strategy"]["certainty_threshold"]
    assert s_th == 65 and c_th == 0.70

    assert assign_quadrant(70, 0.80)["key"] == "right_attack"
    # 边界：恰好 65 分、0.70 确定性 → 右侧进攻
    assert assign_quadrant(65, 0.70)["key"] == "right_attack"
    # 高分但时机差 → 左侧布局
    q = assign_quadrant(70, 0.60)
    assert q["key"] == "left_layout"
    # 低质量但趋势强 → 趋势投机
    assert assign_quadrant(60, 0.80)["key"] == "trend_spec"
    # 双低 → 双重回避
    q = assign_quadrant(60, 0.60)
    assert q["key"] == "double_avoid"
    # 右侧进攻仓位建议 80-100%
    assert "80" in assign_quadrant(80, 0.9)["position"]


# ---------------------------------------------------------------------------
# TC-03 健康度惩罚：A股亏损>30% → 综合分-15、策略锁下半区、仓位≤20%
# ---------------------------------------------------------------------------
def test_tc03_health_penalty():
    # 海外市场不适用
    ov = check_health("港股", loss_ratio=0.9)
    assert ov["penalty"] is False and ov["status"] == "不适用"

    # A股数据不足时不误罚
    nodata = check_health("A股")
    assert nodata["penalty"] is False and nodata["status"] == "数据不足"

    # 亏损占比 35% > 30% → 单项触发
    h = check_health("A股", loss_ratio=0.35)
    assert h["penalty"] is True
    assert h["penalty_score"] == 15
    assert h["status"] == "减弱"

    # 综合分 -15（并被截断在 0~100）
    total = clamp(80 - h["penalty_score"])
    assert total == 65

    # 即使原本是右侧进攻，健康度锁定后也必须压到下半区
    q = assign_quadrant(80, 0.9)
    locked = apply_health_lock(q, h)
    assert locked["key"] in ("trend_spec", "double_avoid")
    assert "20%" in locked["position"]

    # 两项同时触发 → 强制双重回避、0% 仓位
    both = check_health("A股", loss_ratio=0.35, pe_coverage=0.50)
    assert both["both_triggered"] is True and both["status"] == "失效"
    locked2 = apply_health_lock(assign_quadrant(80, 0.9), both)
    assert locked2["key"] == "double_avoid"
    assert locked2["position"] == "0%"


# ---------------------------------------------------------------------------
# TC-04 QDII 熔断：溢价>5% → ETF综合分≤20 且策略=双重回避
# ---------------------------------------------------------------------------
def test_tc04_circuit_breaker_unit():
    # 正常溢价
    assert circuit_breaker(0.01)["force"] is False
    # 3%~5%：质量分封顶，但不熔断
    cb3 = circuit_breaker(0.04)
    assert cb3["cap_quality"] is True and cb3["force"] is False
    # >5%：熔断压分
    cb5 = circuit_breaker(0.06)
    assert cb5["force"] is True and cb5["force_score"] == 20
    assert cb5["status"] == "熔断回避"
    # >10%：极端溢价标注
    cb10 = circuit_breaker(0.11)
    assert cb10["extreme"] is True and cb10["status"] == "极端溢价"

    # 质量分计算：6% 溢价的 QDII，先算质量再由引擎强制压分
    etf = {"fund_scale_yi": 100, "turnover": 5e8, "premium": 0.06,
           "spread_bp": 30, "etf_type": "qdii_us", "market": "美股"}
    dim = score_etf_quality(etf)
    assert dim["circuit"]["force"] is True
    # 模拟引擎熔断动作
    etf_total = min(70 * 0.6 + dim["score"] * 0.4, float(cb5["force_score"]))
    assert etf_total <= 20


def test_tc04_circuit_breaker_persisted(db):
    from app import models as M
    hot = db.query(M.EtfScoreDaily).filter(M.EtfScoreDaily.premium > 0.05).all()
    assert len(hot) > 0, "真实数据中应存在高溢价 QDII"
    for r in hot:
        assert float(r.etf_total_score) <= 20
        assert r.strategy_quadrant == "双重回避"
        assert r.premium_status in ("熔断回避", "极端溢价")


# ---------------------------------------------------------------------------
# TC-05 VIX/恐慌 分类调整：避险资产 ×1.1，权益类 ×0.9
# ---------------------------------------------------------------------------
def test_tc05_panic_classification():
    # A股：ERP=5 → 基础宏观分 85；QVIX=30(>25) 触发
    base_f = {"market": "A股", "erp": 5.0}
    macro_panic = {"qvix": 30.0, "us_10y": 4.5, "fx_usd_cny": 7.2}
    macro_calm = {"qvix": 15.0, "us_10y": 4.5, "fx_usd_cny": 7.2}

    risk = score_macro({**base_f, "asset_class": "risk"}, macro_panic)
    defensive = score_macro({**base_f, "asset_class": "defensive"}, macro_panic)
    neutral = score_macro({**base_f, "asset_class": "neutral"}, macro_panic)
    calm = score_macro({**base_f, "asset_class": "risk"}, macro_calm)

    assert risk["panicked"] is True
    assert risk["panic_mult"] == 0.9
    assert defensive["panic_mult"] == 1.1
    assert neutral["panic_mult"] == 1.0
    # 85 × 0.9 = 76.5；85 × 1.1 = 93.5；平静时不调整
    assert abs(risk["score"] - 76.5) < 0.5
    assert abs(defensive["score"] - 93.5) < 0.5
    assert calm["panicked"] is False
    assert abs(calm["score"] - 85.0) < 0.5


# ---------------------------------------------------------------------------
# TC-06 资金流三重验证：2000亿规模、5000万流入 → 占比过低，不触发
# ---------------------------------------------------------------------------
def test_tc06_fund_flow_triple_verification():
    # 2000 亿元巨型基金，5000 万净流入：占比仅 0.025% < 3% → 不触发
    r = fund_flow_trigger(
        scale_yi=2000.0, share_growth_20d=0.25,
        net_inflow_20d_wan=5000.0, consecutive_pos_days=5,
        consecutive_inflow_wan=5000.0)
    assert r["trigger"] is False
    assert r["checks"]["consecutive_5d"] is False
    assert r["checks"]["inflow_ratio_5d"] == pytest.approx(0.00025, abs=1e-6)

    # 小规模基金（1亿=1万万元），5000万占比 50% > 3%，且份额增>20% → 触发
    r2 = fund_flow_trigger(
        scale_yi=1.0, share_growth_20d=0.25,
        net_inflow_20d_wan=5000.0, consecutive_pos_days=5,
        consecutive_inflow_wan=5000.0)
    assert r2["triple_verified"] is True
    assert r2["trigger"] is True

    # 单日份额暴增 >10% 且净流入 >2000万 → 替代触发
    r3 = fund_flow_trigger(
        scale_yi=2.0, share_growth_20d=0.0, net_inflow_20d_wan=0.0,
        consecutive_pos_days=0, consecutive_inflow_wan=0.0,
        single_day_share_growth=0.15, single_day_inflow_wan=3000.0)
    assert r3["single_day_spike"] is True
    assert r3["trigger"] is True


# ---------------------------------------------------------------------------
# TC-07 列头排序：rank_all 与综合分降序严格一致（前端列头排序的数据不变量）
# ---------------------------------------------------------------------------
def test_tc07_rank_consistency(db):
    from app import models as M
    from sqlalchemy import func
    # 评分为每日快照，按最新评分日校验（与生产读路径一致）
    latest = db.query(func.max(M.IndexScoreDaily.score_date)).scalar()
    rows = (db.query(M.IndexScoreDaily)
            .filter_by(score_date=latest)
            .order_by(M.IndexScoreDaily.rank_all).all())
    scores = [float(r.total_score) for r in rows]
    # rank_all 升序即综合分降序
    assert scores == sorted(scores, reverse=True)
    assert [r.rank_all for r in rows] == list(range(1, len(rows) + 1))
    # 反向（升序）排列同样成立，证明可双向排序
    assert scores[::-1] == sorted(scores)


# ---------------------------------------------------------------------------
# TC-08 视图切换：指数视角与基金视角两套数据均齐备（前端无刷新切换的数据基础）
# ---------------------------------------------------------------------------
def test_tc08_two_views_data(db):
    from app import models as M
    n_idx = db.query(M.IndexScoreDaily).count()
    n_etf = db.query(M.EtfScoreDaily).count()
    assert n_idx >= 10
    assert n_etf >= 100
    # 综合对标视图需要：ETF 能关联到指数
    sample = db.query(M.EtfScoreDaily).filter(M.EtfScoreDaily.index_code.isnot(None)).first()
    assert sample is not None
    idx = db.query(M.IndexScoreDaily).filter_by(index_code=sample.index_code).first()
    assert idx is not None


# ---------------------------------------------------------------------------
# TC-09 前十大权重股：有成分股的指数至少展示前 5 大
# ---------------------------------------------------------------------------
def test_tc09_top_components(db):
    from app import models as M
    from sqlalchemy import func
    # 成分股为每日快照，按最新日期校验（与生产读路径 max(update_date) 一致）
    latest = db.query(func.max(M.IndexComponents.update_date)).scalar()
    assert latest is not None, "应至少有一个指数落了成分股"
    by_index = {}
    for c in db.query(M.IndexComponents).filter_by(update_date=latest).all():
        by_index.setdefault(c.index_code, []).append(c)
    assert len(by_index) > 0, "应至少有一个指数落了成分股"
    for code, comps in by_index.items():
        comps.sort(key=lambda x: x.rank_in_index)
        assert len(comps) >= 5, f"{code} 成分股不足 5 只（实际 {len(comps)}）"
        ranks = [c.rank_in_index for c in comps]
        assert ranks[0] == 1
        assert all(comps[i].weight >= comps[i + 1].weight for i in range(len(comps) - 1))


# ---------------------------------------------------------------------------
# TC-10 计算链下钻：原始值 → 单项分 → 权重 → 加权贡献 完整可审计
# ---------------------------------------------------------------------------
def test_tc10_breakdown_unit():
    # 两个有效指标 + 一个缺失指标：缺失权重必须重分配，贡献=单项分×归一化权重
    inds = [
        Indicator("a", "指标A", 80.0, 0.50, raw="A=80"),
        Indicator("b", "指标B", None, 0.30, raw="数据缺失", missing=True),
        Indicator("c", "指标C", 60.0, 0.20, raw="C=60"),
    ]
    dim = aggregate_dimension(inds)
    assert dim["missing_count"] == 1
    # 有效权重归一：A 0.5/0.7≈0.714，C 0.2/0.7≈0.286
    d = {i["indicator"]: i for i in dim["indicators"]}
    assert d["b"]["weight"] == 0.0 and d["b"]["missing"] is True
    assert d["a"]["weight"] + d["c"]["weight"] == pytest.approx(1.0, abs=1e-3)
    assert d["a"]["contribution"] == pytest.approx(80.0 * d["a"]["weight"], abs=0.1)
    assert d["c"]["contribution"] == pytest.approx(60.0 * d["c"]["weight"], abs=0.1)
    assert d["a"]["raw_value"] == "A=80"
    # 维度分 = 80*0.714 + 60*0.286 ≈ 74.3
    assert dim["score"] == pytest.approx(74.3, abs=0.5)


def test_tc10_breakdown_persisted(db):
    from app import models as M
    rows = (db.query(M.ScoreBreakdown)
            .filter_by(target_type="index").limit(50).all())
    assert len(rows) > 0
    for r in rows:
        if not r.missing:
            assert r.sub_score is not None
            assert r.contribution is not None
            assert r.raw_value not in (None, "")
            # 贡献 ≈ 单项分 × 权重
            assert abs(float(r.contribution) - float(r.sub_score) * float(r.weight)) < 0.6


# ---------------------------------------------------------------------------
# TC-11 移动端适配：前端响应式（卡片式），在 M5 前端构建中验证
# ---------------------------------------------------------------------------
def test_tc11_mobile_responsive_placeholder():
    # 该用例验证的是前端断点/布局（<768px 卡片式），属前端 E2E/视觉范畴；
    # 这里保留验收编号，后端侧保证列表接口返回足够字段以渲染卡片。
    from app.config import CFG as _cfg
    assert _cfg["ranking"]["default_limit"] == 20
    pytest.skip("移动端卡片式布局在 M5 前端阶段通过浏览器/E2E 验证")


# ---------------------------------------------------------------------------
# TC-12 买卖价差差异化阈值：港股 50BP（阈值60）不触发警告
# ---------------------------------------------------------------------------
def test_tc12_spread_differential_thresholds():
    thr = CFG["etf_quality"]["spread_thresholds"]
    assert thr["hk_cross"]["limit_bp"] == 60
    assert thr["cn_core"]["limit_bp"] == 10

    # 港股/跨境 50BP < 60BP 阈值 → 正常，不警告（TC-12 核心断言）
    score, status, _ = _spread_score(50.0, "hk_cross")
    assert status == "正常"
    assert score >= 90

    # 港股 70BP：超出 10BP，按"每超10BP扣1分"扣 1 分 → 警告
    score70, status70, _ = _spread_score(70.0, "hk_cross")
    assert status70 == "警告"
    assert score70 == pytest.approx(99.0, abs=0.5)

    # A股核心宽基 50BP：阈值10，超出40BP，每超1BP扣1分 → 扣40，警告
    score_core, status_core, _ = _spread_score(50.0, "cn_core")
    assert status_core == "警告"
    assert score_core == pytest.approx(60.0, abs=0.5)

    # QDII 美股：仅标注，不扣分
    score_q, status_q, _ = _spread_score(100.0, "qdii_us")
    assert status_q == "仅标注"
    assert score_q >= 85


# ---------------------------------------------------------------------------
# 附加：横截面 Percentile Rank 单调性（横向竞争力的基础）
# ---------------------------------------------------------------------------
def test_cross_rank_monotonic():
    peers = [0.1, 0.2, 0.3, 0.4, 0.5]
    assert cross_rank_score(0.5, peers, True) == 100.0
    assert cross_rank_score(0.1, peers, True) == pytest.approx(20.0, abs=1.0)
    # 值越小越好时取反
    assert cross_rank_score(0.1, peers, False) == 100.0


# ---------------------------------------------------------------------------
# 近 N 年口径：N 年前那一年 1 月首个交易日收盘 → 最新交易日（含今年），按 N 年复利
# ---------------------------------------------------------------------------
def test_multi_horizon_january_start():
    from datetime import date, timedelta
    from app.performance import multi_horizon_stats

    # 构造工作日日线；2022-2025 每年 +10%（年内价格恒定），2026 年价格为 130。
    level = {2022: 100.0, 2023: 110.0, 2024: 121.0, 2025: 133.1, 2026: 130.0}
    rows = []
    d = date(2022, 1, 1)
    end = date(2026, 12, 25)
    while d <= end:
        if d.weekday() < 5:
            rows.append((d, level[d.year]))
        d += timedelta(days=1)

    hs = {h["years"]: h for h in multi_horizon_stats(rows)}

    # 近 1 年 = 2026 年首个交易日（1/1）→ 最新 2026-12-25，价格 130 持平 → 0%
    h1 = hs[1]
    assert h1["start_date"] == "2026-01-01"
    assert h1["end_date"] == "2026-12-25"
    assert h1["annual_return"] == pytest.approx(0.0, abs=1e-4)
    assert h1["price_pctile"] == 100.0
    # 近 2 年 = 2025-01-01 收盘 133.1 → 130，按 2 年开方
    h2 = hs[2]
    assert h2["start_date"] == "2025-01-01"
    assert h2["end_date"] == "2026-12-25"
    assert h2["annual_return"] == pytest.approx((130 / 133.1) ** 0.5 - 1, abs=1e-4)
    # 近 5 年起点年 2022：1/1 为周六，首个交易日 1/3，收盘 100，按 5 年开方
    h5 = hs[5]
    assert h5["start_date"] == "2022-01-03"
    assert h5["end_date"] == "2026-12-25"
    assert h5["annual_return"] == pytest.approx((130 / 100) ** (1 / 5) - 1, abs=1e-4)
    # 近 6 年起点年 2021 完全无数据 → 置空
    assert hs[6]["annual_return"] is None
    assert hs[6]["start_date"] is None

    # 成立较晚的指数（如 2026-05 才上市）：近 1 年取实际首个交易日，真实日期返回；
    # 近 2 年起点年 2025 无数据 → 置空，不造数。
    late = [(d, c) for d, c in rows if d >= date(2026, 5, 13)]
    hsl = {h["years"]: h for h in multi_horizon_stats(late)}
    assert hsl[1]["start_date"] == "2026-05-13"
    assert hsl[1]["end_date"] == "2026-12-25"
    assert hsl[1]["annual_return"] == pytest.approx(0.0, abs=1e-4)
    assert hsl[2]["annual_return"] is None


def test_disconnected_placeholder_prefix_dropped():
    """晚发布指数在 2010 年有几个孤立基点占位行，与 2014 年起的真实行情
    间隔超过一年：占位行不得作为近 17 年起点，也不得进入逐年表。"""
    from datetime import date, timedelta
    from app.performance import (
        multi_horizon_stats, _yearly_breakdown, price_history,
        drop_disconnected_prefix,
    )

    # 2010 年两个恒为 1000 的占位行；2013-12-31 基日点；2014 年起连续日线
    rows = [(date(2010, 9, 9), 1000.0), (date(2010, 9, 29), 1000.0),
            (date(2013, 12, 31), 1000.0)]
    d = date(2014, 1, 1)
    end = date(2026, 12, 25)
    while d <= end:
        if d.weekday() < 5:
            rows.append((d, 1000.0 + (d.year - 2014) * 10))
        d += timedelta(days=1)

    kept = drop_disconnected_prefix(rows)
    assert kept[0][0] == date(2013, 12, 31)  # 基日点与真实序列连续，保留
    assert all(x[0].year >= 2013 for x in kept)

    hs = {h["years"]: h for h in multi_horizon_stats(rows)}
    # 近 13 年起点 2014-01-01 有真实数据
    assert hs[13]["annual_return"] is not None
    assert hs[13]["start_date"] == "2014-01-01"
    # 近 14 年起点年 2013 只有基日点（12-31），按当年首个可得交易日规则保留
    assert hs[14]["start_date"] == "2013-12-31"
    # 近 15/16/17 年需要 2012/2011/2010 年数据：占位行已剔除 → 全部置空
    for n in (15, 16, 17):
        assert hs[n]["annual_return"] is None, n
        assert hs[n]["start_date"] is None, n

    yearly = _yearly_breakdown(rows)
    assert 2010 not in yearly  # 幻影占位年不进逐年表
    assert 2013 in yearly     # 与主序列相连的基日点保留

    hist = price_history(rows, years=20)
    assert hist[0][0] >= "2013-12-31"


def test_continuous_series_not_trimmed():
    """正常连续序列（年内缺口仅为周末/节假日）不得被截断。"""
    from datetime import date, timedelta
    from app.performance import drop_disconnected_prefix
    rows = []
    d = date(2008, 1, 2)
    while d <= date(2026, 12, 25):
        if d.weekday() < 5:
            rows.append((d, 3000.0))
        d += timedelta(days=1)
    kept = drop_disconnected_prefix(rows)
    assert kept == rows


def test_etf_stale_detection():
    from datetime import date
    from app.performance import _is_stale

    # 相差 20 天视为停更；相差 3 天（节假日/周末）不算；缺日期不臆断
    assert _is_stale(date(2026, 9, 4), date(2026, 9, 24)) is True
    assert _is_stale(date(2026, 9, 22), date(2026, 9, 24)) is False
    assert _is_stale(None, date(2026, 9, 24)) is False
    assert _is_stale(date(2026, 9, 4), None) is False


def test_yearly_extreme_dates():
    from datetime import date
    from app.performance import _yearly_breakdown, yearly_risk_stats

    # 2023：全年单边下跌，没有可实现的上涨区间（区间涨幅=0，日期置空）。
    # 2024：3 月见顶 120 → 9 月谷底 90 → 12 月创新高 130。
    # 最深回撤的峰必须锁定在 3 月，不能被 12 月的新高覆盖（峰谷日期需配对）。
    # 2026：先涨到 120（3/10 峰、年内最高），再跌到 90（9/20 谷、年内最低），
    # 年末反弹至 110。区间涨幅只认先低后高：9/20 低点 → 12/25 高点（22.22%），
    # 不能用时间倒挂的 90→120（3/10 高点出现在低点之前）。
    rows = [
        (date(2023, 1, 3), 100.0),
        (date(2023, 6, 1), 80.0),
        (date(2023, 12, 29), 70.0),
        (date(2024, 1, 2), 100.0),
        (date(2024, 3, 10), 120.0),
        (date(2024, 9, 13), 90.0),
        (date(2024, 12, 31), 130.0),
        (date(2025, 1, 6), 100.0),
        (date(2025, 12, 31), 120.0),   # 2025 全年单边上涨，无回撤
        (date(2026, 1, 5), 100.0),
        (date(2026, 3, 10), 120.0),
        (date(2026, 9, 20), 90.0),
        (date(2026, 12, 25), 110.0),
    ]
    yb = _yearly_breakdown(rows)

    # 单边下跌年：区间涨幅为 0 且不返回配对日期
    y23 = yb[2023]
    assert y23["max_drawdown"] == pytest.approx(-0.3, abs=1e-4)
    assert y23["range_gain"] == 0.0
    assert y23["range_low_date"] is None
    assert y23["range_high_date"] is None

    y24 = yb[2024]
    assert y24["max_drawdown"] == pytest.approx(-0.25, abs=1e-4)
    assert y24["mdd_peak_date"] == "2024-03-10"
    assert y24["mdd_trough_date"] == "2024-09-13"
    assert y24["range_low_date"] == "2024-09-13"
    assert y24["range_high_date"] == "2024-12-31"
    assert y24["range_gain"] == pytest.approx(130 / 90 - 1, abs=1e-4)

    y26 = yb[2026]
    assert y26["max_drawdown"] == pytest.approx(-0.25, abs=1e-4)
    assert y26["mdd_peak_date"] == "2026-03-10"
    assert y26["mdd_trough_date"] == "2026-09-20"
    assert y26["range_low_date"] == "2026-09-20"
    assert y26["range_high_date"] == "2026-12-25"
    assert y26["range_gain"] == pytest.approx(110 / 90 - 1, abs=1e-4)

    # 全年单边上涨：回撤为 0，回撤区间日期置空；区间涨幅日期仍返回
    y25 = yb[2025]
    assert y25["max_drawdown"] == 0.0
    assert y25["mdd_peak_date"] is None
    assert y25["mdd_trough_date"] is None
    assert y25["range_low_date"] == "2025-01-06"
    assert y25["range_high_date"] == "2025-12-31"

    # yearly_risk_stats 必须透传极值日期（含 proxy 年份路径）
    stats = {s["year"]: s for s in yearly_risk_stats(rows, n_years=2)}
    assert stats[2026]["mdd_peak_date"] == "2026-03-10"
    assert stats[2026]["mdd_trough_date"] == "2026-09-20"
    assert stats[2026]["range_low_date"] == "2026-09-20"
    assert stats[2026]["range_high_date"] == "2026-12-25"
    assert stats[2025]["mdd_peak_date"] is None


# ---------------------------------------------------------------------------
# 编制方案大白话覆盖表：覆盖官网套话，且代码必须在指数池内、关键规则不丢
# ---------------------------------------------------------------------------
def test_methodology_overrides_cover_boilerplate():
    from app.config import METHODOLOGY_OVERRIDES, methodology_override, INDEX_UNIVERSE

    universe_codes = {item["code"] for item in INDEX_UNIVERSE}
    # 本次重写的 14 只（规模/行业/港股通系列套话 + 截断文案）
    expected = {
        "sh000905", "sh000906", "sz399975", "sz399986", "csiH30199",
        "csiH30217", "csi930697", "sh000932", "sh000933", "csi930967",
        "csiH30455", "shCESHKM", "shCES100", "sh000813",
    }
    assert set(METHODOLOGY_OVERRIDES) == expected
    assert expected <= universe_codes
    for code, text in METHODOLOGY_OVERRIDES.items():
        assert isinstance(text, str) and len(text.strip()) >= 60, code
        # 不能再保留官网家族套话
        assert "分别反映沪深市场不同市值规模" not in text, code
        assert "为反映中证全指指数样本中不同行业公司证券的整体表现" not in text, code


def test_csi500_plain_language_facts():
    from app.config import methodology_override

    txt = methodology_override("sh000905")
    assert txt is not None
    # 关键选股规则必须在（与中证 000907 官方方案一致）
    assert "沪深300" in txt and "500只" in txt
    assert "成交额排名靠后20%" in txt
    assert "不是按盈利能力" in txt
    assert "每" in txt and "6月" in txt and "12月" in txt


def test_methodology_override_unknown_code():
    from app.config import methodology_override
    assert methodology_override("not-an-index") is None
