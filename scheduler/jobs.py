"""
jobs.py -- Async schedulers for collection, aggregation, alerting, and reporting.

CollectionScheduler: runs each collector at its own polling interval
  (CLS/Jin10 every 3s, AKShare/Sina every 5s, spider every 30s).
AnalyticsScheduler: runs sector aggregation (30 min), alert checks (5 min),
  and daily report generation at a configured time.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
from datetime import datetime

from loguru import logger


class CollectionScheduler:
    """Manages periodic collection jobs for all data sources."""

    def __init__(self, collectors: dict, pipeline, interval_config: dict = None):
        self.collectors = collectors
        self.pipeline = pipeline
        self.intervals = interval_config or {
            "cls": 3,          # P0: 3s
            "jin10": 3,        # P0: 3s
            "akshare": 5,      # P0-P1: 5s
            "sina": 5,         # P1: 5s
            "tushare": 10,     # P1: 10s
            "spider": 30,      # P2: 30s
        }
        self._tasks = []
        self._running = False

    async def start(self):
        """Start all collection loops."""
        self._running = True
        logger.info("CollectionScheduler starting...")

        for name, collector in self.collectors.items():
            interval = self.intervals.get(name, 10)
            task = asyncio.create_task(
                self._collection_loop(name, collector, interval)
            )
            self._tasks.append(task)
            logger.info(f"  Scheduled [{name}] every {interval}s")

        logger.info(f"CollectionScheduler started with {len(self._tasks)} collectors")

    async def _collection_loop(self, name: str, collector, interval: int):
        """Main collection loop for a single collector."""
        while self._running:
            try:
                items = await collector.collect()
                if items:
                    processed = self.pipeline.process_batch(items)
                    if processed:
                        p0_count = sum(1 for p in processed if p["priority"] == "P0")
                        if p0_count > 0:
                            logger.info(f"[{name}] {len(processed)} processed, "
                                       f"{p0_count} P0 items!")
            except Exception as e:
                logger.error(f"[{name}] Collection loop error: {e}")

            await asyncio.sleep(interval)

    async def stop(self):
        """Stop all collection loops."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        for name, collector in self.collectors.items():
            try:
                await collector.stop()
            except Exception:
                pass
        logger.info("CollectionScheduler stopped")


class AnalyticsScheduler:
    """Manages periodic analytics: aggregation, alerting, and reporting."""

    def __init__(self, indicators, alert_engine=None, notifier=None,
                 config: dict = None):
        self.indicators = indicators
        self.alert_engine = alert_engine
        self.notifier = notifier
        self.config = config or {}

        self.aggregate_interval = self.config.get(
            "aggregate_interval_minutes", 30) * 60
        self.alert_interval = 300  # Check alerts every 5 minutes
        self.daily_report_time = self.config.get("daily_report_time", "15:30")
        self.weekly_report_day = self.config.get("weekly_report_day", "fri")
        self.weekly_report_time = self.config.get("weekly_report_time", "16:00")

        self._tasks = []
        self._running = False

    async def start(self):
        """Start analytics loops."""
        self._running = True
        logger.info("AnalyticsScheduler starting...")

        # Aggregation loop (every 30 min)
        self._tasks.append(asyncio.create_task(
            self._aggregation_loop()
        ))

        # Alert check loop (every 5 min)
        if self.alert_engine:
            self._tasks.append(asyncio.create_task(
                self._alert_loop()
            ))

        # Daily report loop
        if self.notifier:
            self._tasks.append(asyncio.create_task(
                self._daily_report_loop()
            ))

        logger.info(f"AnalyticsScheduler started with {len(self._tasks)} jobs")

    async def _aggregation_loop(self):
        """Periodically aggregate sector sentiment time-series."""
        # Wait a bit before first run
        await asyncio.sleep(60)
        while self._running:
            try:
                count = self.indicators.aggregate_sector_timeseries(
                    window_minutes=self.aggregate_interval // 60
                )
                logger.debug(f"Aggregation completed: {count} sectors")
            except Exception as e:
                logger.error(f"Aggregation error: {e}")
            await asyncio.sleep(self.aggregate_interval)

    async def _alert_loop(self):
        """Periodically check alert rules."""
        await asyncio.sleep(30)
        while self._running:
            try:
                alerts = self.alert_engine.check_all_rules()
                if alerts:
                    logger.info(f"Alert check: {len(alerts)} alert(s) triggered")
            except Exception as e:
                logger.error(f"Alert check error: {e}")
            await asyncio.sleep(self.alert_interval)

    async def _daily_report_loop(self):
        """Generate and push daily report at configured time."""
        while self._running:
            now = datetime.now()
            target_h, target_m = map(int, self.daily_report_time.split(":"))

            # Calculate seconds until next report time
            target = now.replace(hour=target_h, minute=target_m, second=0)
            if now >= target:
                # Already past today's time, wait until tomorrow
                target = target.replace(day=target.day + 1)
            wait_seconds = (target - now).total_seconds()

            logger.info(f"Next daily report at {self.daily_report_time} "
                       f"(in {wait_seconds/3600:.1f}h)")
            await asyncio.sleep(min(wait_seconds, 3600))

            # Check if it's time
            now = datetime.now()
            if now.hour == target_h and now.minute == target_m:
                try:
                    report = self.indicators.generate_daily_report()
                    if self.notifier:
                        self.notifier.push_daily_report(report)
                    logger.info("Daily report generated and pushed")
                except Exception as e:
                    logger.error(f"Daily report error: {e}")
                # Sleep past the minute to avoid duplicate
                await asyncio.sleep(120)

    async def stop(self):
        self._running = False
        for task in self._tasks:
            task.cancel()
        logger.info("AnalyticsScheduler stopped")
