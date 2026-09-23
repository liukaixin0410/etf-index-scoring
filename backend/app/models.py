"""数据库表模型：PRD 五张业务表 + 四张支撑表（快照/日线/计算链/日志）。"""
from datetime import date, datetime
from sqlalchemy import (
    Column, String, Date, DateTime, Numeric, Boolean, Integer, JSON, Text,
    UniqueConstraint, BigInteger,
)
from .database import Base

# 跨库自增主键：PostgreSQL 用 BIGINT（BIGSERIAL），SQLite 必须用 INTEGER 才能自增
BigIntPK = BigInteger().with_variant(Integer, "sqlite")


class IndexInfo(Base):
    __tablename__ = "index_info"
    index_code = Column(String(20), primary_key=True)
    index_name = Column(String(100), nullable=False)
    index_type = Column(String(20))
    market = Column(String(10))
    asset_class = Column(String(20), default="risk")
    update_date = Column(Date)
    # ---- 编制方案（公开编制方法）----
    index_full_name = Column(String(150))   # 指数全称
    base_date = Column(String(20))          # 基日
    base_point = Column(String(20))         # 基点
    publish_date = Column(String(20))       # 发布日
    rebalance_freq = Column(String(20))     # 调样频率
    cons_number = Column(Integer)           # 成分数量
    methodology = Column(Text)              # 编制方案/指数简介
    methodology_url = Column(String(250))   # 官方编制方案链接
    publisher = Column(String(50))          # 编制机构（中证/国证/恒生/MSCI…）
    # ---- 近 1/3/5/10 年年化收益率（小数，由指数日线计算；成立不足年限为空）----
    ret_1y = Column(Numeric(8, 4))
    ret_3y = Column(Numeric(8, 4))
    ret_5y = Column(Numeric(8, 4))
    ret_10y = Column(Numeric(8, 4))


class IndexScoreDaily(Base):
    __tablename__ = "index_score_daily"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    index_code = Column(String(20), nullable=False, index=True)
    index_name = Column(String(100))
    score_date = Column(Date, nullable=False, index=True)
    total_score = Column(Numeric(5, 2))
    vertical_score = Column(Numeric(5, 2))
    horizontal_score = Column(Numeric(5, 2))
    valuation_score = Column(Numeric(5, 2))
    tech_score = Column(Numeric(5, 2))
    fund_score = Column(Numeric(5, 2))
    macro_score = Column(Numeric(5, 2))
    health_penalty = Column(Boolean, default=False)
    health_status = Column(String(20))
    certainty_factor = Column(Numeric(3, 2))
    strategy_quadrant = Column(String(20))
    position_advice = Column(String(50))
    bargain_score = Column(Numeric(5, 2))
    bargain_safety = Column(Numeric(5, 2))
    bargain_oversold = Column(Numeric(5, 2))
    bargain_capital = Column(Numeric(5, 2))
    bargain_grade = Column(String(30))
    rank_all = Column(Integer)
    rank_market = Column(Integer)
    source_tags = Column(JSON)
    quadrant_signal = Column(String(20))
    grade_label = Column(String(20))
    confidence = Column(String(10))
    missing_count = Column(Integer, default=0)
    __table_args__ = (UniqueConstraint("index_code", "score_date", name="uk_index_date"),)


class IndexComponents(Base):
    __tablename__ = "index_components"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    index_code = Column(String(20), nullable=False, index=True)
    component_code = Column(String(20), nullable=False)
    component_name = Column(String(100), nullable=False)
    weight = Column(Numeric(8, 4))
    rank_in_index = Column(Integer)
    pe_percentile = Column(Numeric(5, 2))
    return_20d = Column(Numeric(8, 4))
    day_change = Column(Numeric(8, 4))
    pe = Column(Numeric(12, 2))
    price = Column(Numeric(14, 3))
    price_pctile_1y = Column(Numeric(5, 2))
    pe_pctile_1y = Column(Numeric(5, 2))
    pb = Column(Numeric(12, 2))
    pb_pctile_1y = Column(Numeric(5, 2))
    is_loss = Column(Boolean)
    performance = Column(JSON)           # 近1~10年年化收益+价格分位 [{years,annual_return,price_pctile,samples}]
    update_date = Column(Date, nullable=False)
    __table_args__ = (
        UniqueConstraint("index_code", "component_code", "update_date", name="uk_index_component"),
    )


class EtfInfo(Base):
    __tablename__ = "etf_info"
    etf_code = Column(String(20), primary_key=True)
    etf_name = Column(String(100), nullable=False)
    index_code = Column(String(20), index=True)
    fund_scale = Column(Numeric(20, 4))   # 亿元
    list_date = Column(Date)
    fee_rate = Column(Numeric(8, 4))
    etf_type = Column(String(20))         # cn_core/cn_sector/hk_cross/qdii_us
    market = Column(String(10))
    # ---- 历史年化收益（小数，0.05=5%；成立不足年限为 NULL）----
    ret_1y = Column(Numeric(9, 4))
    ret_3y = Column(Numeric(9, 4))
    ret_5y = Column(Numeric(9, 4))
    ret_10y = Column(Numeric(9, 4))
    list_date_raw = Column(String(20))    # 上市日期（原始文本，用于成立年限判断）


class EtfDailyBar(Base):
    """ETF 日线（自存，供历史年化收益计算）。"""
    __tablename__ = "etf_daily_bar"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    etf_code = Column(String(20), nullable=False, index=True)
    trade_date = Column(Date, nullable=False)
    close = Column(Numeric(12, 4))
    __table_args__ = (UniqueConstraint("etf_code", "trade_date", name="uk_etf_bar"),)


class EtfScoreDaily(Base):
    __tablename__ = "etf_score_daily"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    etf_code = Column(String(20), nullable=False, index=True)
    etf_name = Column(String(100))
    index_code = Column(String(20))
    score_date = Column(Date, nullable=False, index=True)
    fund_quality_score = Column(Numeric(5, 2))
    etf_total_score = Column(Numeric(5, 2))
    premium = Column(Numeric(8, 4))
    premium_status = Column(String(20))
    spread_bp = Column(Numeric(8, 2))
    spread_status = Column(String(20))
    turnover = Column(Numeric(20, 4))
    strategy_quadrant = Column(String(20))
    position_advice = Column(String(50))
    grade_label = Column(String(20))
    confidence = Column(String(10))
    missing_count = Column(Integer, default=0)
    __table_args__ = (UniqueConstraint("etf_code", "score_date", name="uk_etf_date"),)


# ---------------- 支撑表 ----------------

class EtfSpotSnapshot(Base):
    """ETF 每日原始快照（份额序列自建 + 审计重算）。"""
    __tablename__ = "etf_spot_snapshot"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    snapshot_date = Column(Date, nullable=False, index=True)
    etf_code = Column(String(20), nullable=False)
    etf_name = Column(String(100))
    price = Column(Numeric(12, 4))
    iopv = Column(Numeric(12, 4))
    premium = Column(Numeric(8, 4))       # 正=溢价，负=折价（小数）
    bid = Column(Numeric(12, 4))
    ask = Column(Numeric(12, 4))
    spread_bp = Column(Numeric(8, 2))
    shares = Column(Numeric(24, 4))
    total_mv = Column(Numeric(20, 4))     # 总市值（元）
    turnover = Column(Numeric(20, 4))
    main_net_inflow = Column(Numeric(20, 4))
    __table_args__ = (UniqueConstraint("snapshot_date", "etf_code", name="uk_snap"),)


class IndexDailyBar(Base):
    """指数日线（自存，供技术面/历史分位计算）。"""
    __tablename__ = "index_daily_bar"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    index_code = Column(String(20), nullable=False, index=True)
    trade_date = Column(Date, nullable=False)
    open = Column(Numeric(12, 4))
    high = Column(Numeric(12, 4))
    low = Column(Numeric(12, 4))
    close = Column(Numeric(12, 4))
    volume = Column(Numeric(24, 4))
    __table_args__ = (UniqueConstraint("index_code", "trade_date", name="uk_bar"),)


class ComponentDailyBar(Base):
    """成分股日线（复权收盘，供个股近 1~10 年年化/价格分位计算）。"""
    __tablename__ = "component_daily_bar"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    stock_code = Column(String(20), nullable=False, index=True)  # 腾讯归一化代码 sh600519/hk00700/usAAPL
    trade_date = Column(Date, nullable=False)
    close = Column(Numeric(14, 4))
    __table_args__ = (UniqueConstraint("stock_code", "trade_date", name="uk_component_bar"),)


class IndexValuationBar(Base):
    """指数估值历史（PE/PB，月频；供估值分位与 ERP 计算）。"""
    __tablename__ = "index_valuation_bar"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    index_code = Column(String(20), nullable=False, index=True)
    trade_date = Column(Date, nullable=False)
    pe = Column(Numeric(12, 4))
    pb = Column(Numeric(12, 4))
    dividend_yield = Column(Numeric(10, 4))
    source = Column(String(16))  # legu=乐咕官方月频 / synth=成分股加权合成 / csindex=中证官网指标文件
    __table_args__ = (UniqueConstraint("index_code", "trade_date", name="uk_val"),)


class MacroDaily(Base):
    """全市场宏观快照（每日一行；供宏观适配性与恐慌调整）。"""
    __tablename__ = "macro_daily"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False, unique=True)
    cn_10y = Column(Numeric(8, 4))     # 中国10年期国债收益率 %
    us_10y = Column(Numeric(8, 4))     # 美国10年期国债收益率 %
    fx_usd_cny = Column(Numeric(10, 4))  # 美元兑人民币中间价
    qvix = Column(Numeric(8, 4))       # A股 QVIX 恐慌指标
    hk_vol_20d = Column(Numeric(8, 4))  # 恒生指数近20日年化波动率 %
    us_vol_20d = Column(Numeric(8, 4))  # 标普500近20日年化波动率 %


class ScoreBreakdown(Base):
    """计算链：原始值 → 单项分 → 加权贡献。"""
    __tablename__ = "score_breakdown"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    score_date = Column(Date, nullable=False, index=True)
    target_type = Column(String(10), nullable=False)   # index / etf
    target_code = Column(String(20), nullable=False)
    dimension = Column(String(20))
    indicator = Column(String(50))
    raw_value = Column(String(200))
    sub_score = Column(Numeric(5, 2))
    weight = Column(Numeric(6, 4))
    contribution = Column(Numeric(5, 2))
    missing = Column(Boolean, default=False)
    __table_args__ = (
        UniqueConstraint("score_date", "target_type", "target_code", "indicator",
                         name="uk_breakdown"),
    )


class PipelineRunLog(Base):
    __tablename__ = "pipeline_run_log"
    id = Column(BigIntPK, primary_key=True, autoincrement=True)
    run_date = Column(Date, nullable=False)
    started_at = Column(DateTime, default=datetime.now)
    finished_at = Column(DateTime)
    status = Column(String(10))
    indexes_scored = Column(Integer, default=0)
    etfs_scored = Column(Integer, default=0)
    failed_items = Column(JSON)
    data_confidence = Column(String(10))
    message = Column(String(500))
