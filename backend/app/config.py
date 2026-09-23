"""全局配置加载：读取 config/scoring_config.yaml + 环境变量。"""
import os
import json
from pathlib import Path
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = Path(os.getenv("SCORING_CONFIG", PROJECT_ROOT / "config" / "scoring_config.yaml"))
ETF_INDEX_MAP_PATH = PROJECT_ROOT / "config" / "etf_index_map.json"
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    CFG = yaml.safe_load(f)

# 数据库：默认 SQLite（免安装），DATABASE_URL 指向 postgresql 时切换
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{DATA_DIR / 'etf.db'}"
)

INDEX_UNIVERSE = CFG["index_universe"]
UNIVERSE_BY_CODE = {item["code"]: item for item in INDEX_UNIVERSE}

# ETF代码 → 跟踪指数代码 静态映射（由全市场ETF"跟踪标的"反推生成，缺失时降级关键词规则）
ETF_INDEX_MAP: dict = {}
if ETF_INDEX_MAP_PATH.exists():
    with open(ETF_INDEX_MAP_PATH, "r", encoding="utf-8") as f:
        ETF_INDEX_MAP = json.load(f)
