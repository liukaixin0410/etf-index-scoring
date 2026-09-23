-- ====================================================================
-- ETF 智能评分系统 · PostgreSQL 初始化建表脚本（v5.4.2）
-- 与 backend/app/models.py 保持一致；SQLite 模式由 SQLAlchemy 自动建表。
-- ====================================================================

-- 指数信息表
CREATE TABLE IF NOT EXISTS index_info (
    index_code   VARCHAR(20) PRIMARY KEY,
    index_name   VARCHAR(100) NOT NULL,
    index_type   VARCHAR(20),
    market       VARCHAR(10),
    asset_class  VARCHAR(20) DEFAULT 'risk',
    update_date  DATE
);

-- 指数日评分表（核心表）
CREATE TABLE IF NOT EXISTS index_score_daily (
    id                 BIGSERIAL PRIMARY KEY,
    index_code         VARCHAR(20) NOT NULL,
    index_name         VARCHAR(100),
    score_date         DATE NOT NULL,
    total_score        NUMERIC(5,2),
    vertical_score     NUMERIC(5,2),
    horizontal_score   NUMERIC(5,2),
    valuation_score    NUMERIC(5,2),
    tech_score         NUMERIC(5,2),
    fund_score         NUMERIC(5,2),
    macro_score        NUMERIC(5,2),
    health_penalty     BOOLEAN DEFAULT FALSE,
    health_status      VARCHAR(20),
    certainty_factor   NUMERIC(3,2),
    strategy_quadrant  VARCHAR(20),
    position_advice    VARCHAR(50),
    bargain_score      NUMERIC(5,2),
    bargain_safety     NUMERIC(5,2),
    bargain_oversold   NUMERIC(5,2),
    bargain_capital    NUMERIC(5,2),
    bargain_grade      VARCHAR(30),
    rank_all           INT,
    rank_market        INT,
    source_tags        JSONB,
    quadrant_signal    VARCHAR(20),
    grade_label        VARCHAR(20),
    confidence         VARCHAR(10),
    missing_count      INT DEFAULT 0,
    CONSTRAINT uk_index_date UNIQUE (index_code, score_date)
);
CREATE INDEX IF NOT EXISTS idx_index_score_code ON index_score_daily(index_code);
CREATE INDEX IF NOT EXISTS idx_index_score_date ON index_score_daily(score_date);

-- 指数成分股权重表
CREATE TABLE IF NOT EXISTS index_components (
    id              BIGSERIAL PRIMARY KEY,
    index_code      VARCHAR(20) NOT NULL,
    component_code  VARCHAR(20) NOT NULL,
    component_name  VARCHAR(100) NOT NULL,
    weight          NUMERIC(8,4),
    rank_in_index   INT,
    pe_percentile   NUMERIC(5,2),
    return_20d      NUMERIC(8,4),
    is_loss         BOOLEAN,
    update_date     DATE NOT NULL,
    CONSTRAINT uk_index_component UNIQUE (index_code, component_code, update_date)
);
CREATE INDEX IF NOT EXISTS idx_components_code ON index_components(index_code);

-- ETF 信息表
CREATE TABLE IF NOT EXISTS etf_info (
    etf_code    VARCHAR(20) PRIMARY KEY,
    etf_name    VARCHAR(100) NOT NULL,
    index_code  VARCHAR(20),
    fund_scale  NUMERIC(20,4),
    list_date   DATE,
    fee_rate    NUMERIC(8,4),
    etf_type    VARCHAR(20),
    market      VARCHAR(10)
);
CREATE INDEX IF NOT EXISTS idx_etf_info_index ON etf_info(index_code);

-- ETF 日评分表
CREATE TABLE IF NOT EXISTS etf_score_daily (
    id                  BIGSERIAL PRIMARY KEY,
    etf_code            VARCHAR(20) NOT NULL,
    etf_name            VARCHAR(100),
    index_code          VARCHAR(20),
    score_date          DATE NOT NULL,
    fund_quality_score  NUMERIC(5,2),
    etf_total_score     NUMERIC(5,2),
    premium             NUMERIC(8,4),
    premium_status      VARCHAR(20),
    spread_bp           NUMERIC(8,2),
    spread_status       VARCHAR(20),
    turnover            NUMERIC(20,4),
    strategy_quadrant   VARCHAR(20),
    position_advice     VARCHAR(50),
    grade_label         VARCHAR(20),
    confidence          VARCHAR(10),
    missing_count       INT DEFAULT 0,
    CONSTRAINT uk_etf_date UNIQUE (etf_code, score_date)
);
CREATE INDEX IF NOT EXISTS idx_etf_score_code ON etf_score_daily(etf_code);
CREATE INDEX IF NOT EXISTS idx_etf_score_date ON etf_score_daily(score_date);

-- ETF 每日原始快照（份额序列自建 + 审计重算）
CREATE TABLE IF NOT EXISTS etf_spot_snapshot (
    id               BIGSERIAL PRIMARY KEY,
    snapshot_date    DATE NOT NULL,
    etf_code         VARCHAR(20) NOT NULL,
    etf_name         VARCHAR(100),
    price            NUMERIC(12,4),
    iopv             NUMERIC(12,4),
    premium          NUMERIC(8,4),
    bid              NUMERIC(12,4),
    ask              NUMERIC(12,4),
    spread_bp        NUMERIC(8,2),
    shares           NUMERIC(24,4),
    total_mv         NUMERIC(20,4),
    turnover         NUMERIC(20,4),
    main_net_inflow  NUMERIC(20,4),
    CONSTRAINT uk_snap UNIQUE (snapshot_date, etf_code)
);
CREATE INDEX IF NOT EXISTS idx_snap_date ON etf_spot_snapshot(snapshot_date);

-- 指数日线（自存，供技术面/历史分位计算）
CREATE TABLE IF NOT EXISTS index_daily_bar (
    id           BIGSERIAL PRIMARY KEY,
    index_code   VARCHAR(20) NOT NULL,
    trade_date   DATE NOT NULL,
    open         NUMERIC(12,4),
    high         NUMERIC(12,4),
    low          NUMERIC(12,4),
    close        NUMERIC(12,4),
    volume       NUMERIC(24,4),
    CONSTRAINT uk_bar UNIQUE (index_code, trade_date)
);
CREATE INDEX IF NOT EXISTS idx_bar_code ON index_daily_bar(index_code);

-- 指数估值历史（PE/PB 月频）
CREATE TABLE IF NOT EXISTS index_valuation_bar (
    id               BIGSERIAL PRIMARY KEY,
    index_code       VARCHAR(20) NOT NULL,
    trade_date       DATE NOT NULL,
    pe               NUMERIC(12,4),
    pb               NUMERIC(12,4),
    dividend_yield   NUMERIC(10,4),
    CONSTRAINT uk_val UNIQUE (index_code, trade_date)
);
CREATE INDEX IF NOT EXISTS idx_val_code ON index_valuation_bar(index_code);

-- 全市场宏观快照（每日一行）
CREATE TABLE IF NOT EXISTS macro_daily (
    id           BIGSERIAL PRIMARY KEY,
    trade_date   DATE NOT NULL UNIQUE,
    cn_10y       NUMERIC(8,4),
    us_10y       NUMERIC(8,4),
    fx_usd_cny   NUMERIC(10,4),
    qvix         NUMERIC(8,4),
    hk_vol_20d   NUMERIC(8,4),
    us_vol_20d   NUMERIC(8,4)
);

-- 计算链：原始值 → 单项分 → 加权贡献
CREATE TABLE IF NOT EXISTS score_breakdown (
    id           BIGSERIAL PRIMARY KEY,
    score_date   DATE NOT NULL,
    target_type  VARCHAR(10) NOT NULL,
    target_code  VARCHAR(20) NOT NULL,
    dimension    VARCHAR(20),
    indicator    VARCHAR(50),
    raw_value    VARCHAR(200),
    sub_score    NUMERIC(5,2),
    weight       NUMERIC(6,4),
    contribution NUMERIC(5,2),
    missing      BOOLEAN DEFAULT FALSE,
    CONSTRAINT uk_breakdown UNIQUE (score_date, target_type, target_code, indicator)
);
CREATE INDEX IF NOT EXISTS idx_breakdown_date ON score_breakdown(score_date);

-- 管道运行日志
CREATE TABLE IF NOT EXISTS pipeline_run_log (
    id               BIGSERIAL PRIMARY KEY,
    run_date         DATE NOT NULL,
    started_at       TIMESTAMP DEFAULT now(),
    finished_at      TIMESTAMP,
    status           VARCHAR(10),
    indexes_scored   INT DEFAULT 0,
    etfs_scored      INT DEFAULT 0,
    failed_items     JSONB,
    data_confidence  VARCHAR(10),
    message          VARCHAR(500)
);
