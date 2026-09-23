# ETF 智能评分系统

面向个人投资者的投资决策辅助工具，回答三个问题：**这个指数/基金好不好、现在该不该买、买多少**。

- 第一层：**指数评分**（纵向自身状态 50% + 横向全市场竞争力 50%）
- 第二层：**ETF 评分**（跟踪指数综合分 60% + 基金质量分 40%，含 QDII 高溢价熔断）
- 顶层：**综合评分 + 确定性系数 → 四象限策略**（右侧进攻 / 左侧布局 / 趋势投机 / 双重回避）

评分规则版本：**v5.4.2**，全部权重/阈值集中在 [`config/scoring_config.yaml`](config/scoring_config.yaml)，代码不硬编码。

> ⚠️ 本系统仅为投资研究与决策辅助工具，所有评分基于公开历史数据，不构成任何投资建议。市场有风险，投资需谨慎。

---

## 功能清单

| 编号 | 功能 | 说明 |
|------|------|------|
| F-01 | Top 20 排行榜 | 默认综合评分降序，展示核心字段 |
| F-02 | 指数详情页 | 完整评分 + 前十大权重股 + 关联 ETF |
| F-03 | 基金详情页 | 基金质量分 + 跟踪指数简版信息 |
| F-04 | 搜索 | 指数/ETF 名称与代码模糊搜索（≥2 字符实时匹配）|
| F-05 | 策略类型筛选 | 全部/宽基/成长/周期/海外价值/海外成长 |
| F-06 | 三视图切换 | 指数视角 / 基金视角 / 综合对标（无刷新）|
| F-07 | 四象限策略 | 综合分 + 确定性系数 → 策略指令 + 仓位建议 |
| F-08 | 买入时机分 | 估值安全边际 + 超跌程度 + 抄底资金 |
| F-09 | 前十大权重股 | 默认 5 大，点击展开全部 10 大 |
| F-10 | 列头排序 | 数值列点击切换升/降序 |
| F-11 | 每日自动更新 | 交易日收盘后（默认 16:40）自动采集 + 重算 |
| F-12 | 响应式适配 | 桌面（≥1024）/ 平板（768–1024）/ 移动（<768）|

---

## 技术栈

| 层 | 选型 |
|----|------|
| 前端 | React 18 + TypeScript + Vite + Ant Design 5 + ECharts |
| 后端 | Python + FastAPI + SQLAlchemy + APScheduler |
| 数据库 | PostgreSQL（本地默认 SQLite，免安装；`DATABASE_URL` 一键切换）|
| 数据源 | akshare（指数行情/估值、ETF 快照、成分股、宏观）|
| 部署 | 前端可部署 GitHub Pages / IGA Pages；后端 Docker / uvicorn |

---

## 目录结构

```
ETF/
├── frontend/            # React + TS + AntD + ECharts 前端
│   ├── src/api/         # 接口类型与请求封装
│   ├── src/components/  # 表格、仪表盘、搜索、计算链等组件
│   ├── src/pages/       # 首页 / 指数详情 / 基金详情 / 关于
│   └── vite.config.ts   # 开发代理 /api → 后端
├── backend/
│   ├── app/             # FastAPI（main.py 只读接口）+ 模型/配置/数据库
│   ├── pipeline/        # 数据采集（akshare adapters）
│   ├── scoring/         # 评分引擎（估值/技术/资金/宏观/横向/确定性/策略…）
│   ├── scheduler.py     # 每日定时任务（F-11）
│   └── tests/           # 验收测试（TC-01~TC-12）
├── config/
│   └── scoring_config.yaml   # 全部权重/阈值/类型档案/调度时间
├── migrations/
│   └── 001_init.sql     # PostgreSQL 建表脚本
├── data/
│   └── etf.db           # SQLite 本地库（运行后生成/更新）
└── docker-compose.yml
```

**读写分离**：`pipeline` 只写原始表、`scoring.engine` 只写评分快照表；网站 API 只读每日快照，支持历史回溯。

---

## 快速开始

### 1) 后端（FastAPI + 评分引擎）

需要 Python 3.9+。**所有后端命令都在 `backend/` 目录下运行。**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # 可选
pip install -r requirements.txt
```

首次/每日拉取数据并计算评分（SQLite 自动建库于 `data/etf.db`）：

```bash
python -m pipeline.collect     # 采集原始数据（指数/ETF/成分股/宏观）
python -m scoring.engine       # 计算评分并落库快照
```

启动 API 服务：

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

- 接口根：<http://127.0.0.1:8765/>
- Swagger 文档：<http://127.0.0.1:8765/docs>

### 2) 前端（React + Vite）

需要 Node 18+。在 `frontend/` 目录：

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 ，/api 自动代理到 127.0.0.1:8765
```

- 类型检查：`npm run check`
- 生产构建：`npm run build`（产物在 `frontend/dist/`，资源路径为相对路径，可直接托管到 Pages）
- 后端地址非默认时：设置 `VITE_API_TARGET=http://host:port`（开发代理）或 `VITE_API_BASE`（生产直连）

### 3) 每日自动更新（F-11）

常驻定时任务（默认每周一至周五 16:40，Asia/Shanghai，时间在 `config/scoring_config.yaml` 的 `scheduler` 段配置）：

```bash
cd backend
python -m scheduler                 # 启动常驻调度器
python -m scheduler --now           # 立即执行一次（采集 + 评分）后退出
python -m scheduler --now --score-only   # 只重算评分（离线，不触网）
```

也可用环境变量覆盖时间：`SCHED_HOUR` / `SCHED_MINUTE`。
CI/CD（如 GitHub Actions）可在每日定时工作流中执行 `python -m scheduler --now`。

---

## Docker（可选）

默认后端使用容器内 SQLite，数据目录挂载到宿主机 `./data`：

```bash
docker compose up -d --build backend    # API: http://localhost:8000
```

使用 PostgreSQL：取消 `docker-compose.yml` 中 `db` 服务与 `DATABASE_URL`、`depends_on` 的注释后：

```bash
docker compose up -d db
docker compose up -d --build backend
```

`migrations/001_init.sql` 会在 Postgres 容器首次启动时自动执行。

---

## 核心评分规则（v5.4.2 摘要）

- **指数综合分** = 纵向自身状态分 × 50% + 横向全市场竞争力分 × 50%
  - 纵向四维按指数类型档案加权：估值面 / 技术面 / 资金面 / 宏观适配性
  - 横向 = 估值吸引力、超额动量、资金净流入、风险调整收益四项 **Percentile Rank** 的加权平均
- **ETF 综合分** = 跟踪指数综合分 × 60% + 基金质量分 × 40%
- **确定性系数** = 0.40×趋势一致性 + 0.30×市场状态 + 0.30×历史胜率（仅用于策略分型）
- **四象限**：综合分 ≥65 且确定性 ≥0.7 → 🟢 右侧进攻（80–100%）；≥65 且 <0.7 → 🟡 左侧布局（10–20%）；<65 且 ≥0.7 → 🟠 趋势投机（20–30%）；<65 且 <0.7 → 🔴 双重回避（0%）
- **健康度**（仅 A 股）：亏损公司占比 >30% 或 PE 覆盖率 <60% → 综合分 −15 且策略锁定下半区
- **QDII 高溢价熔断**：溢价 >5% → ETF 综合分强制 ≤20、策略锁定双重回避、仓位 0%；>10% 标注极端溢价
- **买入时机分**：独立逆向指标（越便宜/越超跌/有抄底资金 → 越高）
- **缺数据不凑分**：指标缺失时权重自动重分配，并标注置信度（✅ 完整 / ⚪ 中等 / ⚠️ 较低）

完整规则见 `config/scoring_config.yaml` 与 `backend/scoring/`。

---

## API 一览

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/top` | GET | 排行榜（`view`=index/etf/compare，`strategy`，`order_by`，`order_dir`，`limit`）|
| `/api/index/{code}` | GET | 指数详情（评分/买入时机/权重股/关联 ETF/计算链）|
| `/api/etf/{code}` | GET | 基金详情（质量拆解/价差阈值/熔断/跟踪指数）|
| `/api/search?q=` | GET | 指数/ETF 模糊搜索 |
| `/api/about` | GET | 系统说明、公式、等级与置信度图例、数据更新时间 |

---

## 测试

```bash
cd backend
python -m pytest tests/ -v
```

覆盖验收用例 TC-01~TC-12：评分区间、策略分型、健康度惩罚、QDII 熔断、VIX 分类调整、资金流三重验证、列头排序、视图切换、权重股、计算链下钻、价差差异化阈值等。

---

## 部署说明（前端静态托管）

前端使用 HashRouter 与相对资源路径，`npm run build` 后的 `dist/` 可直接上传到任意静态托管（GitHub Pages / IGA Pages / Pages Drop）。生产环境若后端独立部署，构建时设置 `VITE_API_BASE` 指向后端域名（后端已开启 CORS）。
