# -*- coding: utf-8 -*-
"""每日自动更新（F-11）：交易日收盘后自动「采集原始数据 → 重算评分」。

用法（须在 backend/ 目录下运行）：
    python -m scheduler            # 启动常驻定时任务（阻塞，按 config 里 scheduler 配置执行）
    python -m scheduler --now      # 立即执行一次完整流水线（采集 + 评分）后退出
    python -m scheduler --now --score-only   # 只重算评分，不采集

也可用环境变量覆盖时间：SCHED_HOUR / SCHED_MINUTE。
部署：本地常驻、docker、或 GitHub Actions 定时调用 `python -m scheduler --now` 均可。
"""
from __future__ import annotations
import argparse
import logging
import os
import sys
import traceback
from datetime import datetime

from app.config import CFG

log = logging.getLogger("etf.scheduler")


def run_daily_pipeline(run_collect: bool = True, run_score: bool = True) -> dict:
    """采集 → 评分 的完整每日流水线。任一步失败都记录日志但不中断下一步。"""
    started = datetime.now()
    log.info("===== 每日流水线开始 %s =====", started.strftime("%Y-%m-%d %H:%M:%S"))
    summary = {"collect": None, "score": None, "errors": []}

    if run_collect:
        try:
            from pipeline.collect import run_collect as _collect
            log.info("[1/2] 开始采集原始数据 ...")
            _collect()
            summary["collect"] = "ok"
            log.info("[1/2] 原始数据采集完成")
        except Exception:  # noqa: BLE001
            summary["errors"].append("collect")
            log.error("采集失败：\n%s", traceback.format_exc())
    else:
        log.info("[1/2] 跳过采集（--score-only）")

    if run_score:
        try:
            from scoring.engine import run_engine
            log.info("[2/2] 开始重算评分 ...")
            result = run_engine() or {}
            summary["score"] = result
            log.info("[2/2] 评分完成：指数 %s / ETF %s",
                     result.get("indexes"), result.get("etfs"))
        except Exception:  # noqa: BLE001
            summary["errors"].append("score")
            log.error("评分失败：\n%s", traceback.format_exc())
    else:
        log.info("[2/2] 跳过评分")

    elapsed = (datetime.now() - started).total_seconds()
    log.info("===== 每日流水线结束，用时 %.1f 秒，状态：%s =====",
             elapsed, "成功" if not summary["errors"] else f"失败环节 {summary['errors']}")
    return summary


def build_scheduler():
    """构造 APScheduler 阻塞调度器（交易日收盘后触发）。"""
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger

    sc = CFG.get("scheduler", {})
    hour = int(os.getenv("SCHED_HOUR", sc.get("hour", 16)))
    minute = int(os.getenv("SCHED_MINUTE", sc.get("minute", 40)))
    day_of_week = sc.get("day_of_week", "mon-fri")
    tz = sc.get("timezone", "Asia/Shanghai")
    do_collect = bool(sc.get("run_collect", True))
    do_score = bool(sc.get("run_score", True))

    sched = BlockingScheduler(timezone=tz)
    trigger = CronTrigger(day_of_week=day_of_week, hour=hour, minute=minute, timezone=tz)
    sched.add_job(
        lambda: run_daily_pipeline(do_collect, do_score),
        trigger=trigger,
        id="daily_etf_pipeline",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
    )
    log.info("定时任务已注册：每周[%s] %02d:%02d（%s）执行 采集=%s 评分=%s",
             day_of_week, hour, minute, tz, do_collect, do_score)
    return sched


def main() -> int:
    parser = argparse.ArgumentParser(description="ETF 评分系统每日更新任务")
    parser.add_argument("--now", action="store_true", help="立即执行一次流水线后退出")
    parser.add_argument("--score-only", action="store_true", help="只重算评分，不采集")
    parser.add_argument("--collect-only", action="store_true", help="只采集，不评分")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s | %(message)s")

    if args.now:
        summary = run_daily_pipeline(
            run_collect=not args.score_only,
            run_score=not args.collect_only,
        )
        return 0 if not summary["errors"] else 1

    sched = build_scheduler()
    log.info("调度器启动，按 Ctrl+C 退出。")
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("调度器停止。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
