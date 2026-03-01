"""
main.py -- Entry point for the FinGPT Emotion system.

Boots up data collectors, the NLP processing pipeline,
sentiment models, analytics indicators, and the alert engine.
Runs everything as concurrent asyncio tasks until Ctrl-C.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
import os
import signal
import sys

import yaml
from dotenv import load_dotenv
from loguru import logger

# Configure logging
logger.remove()
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:HH:mm:ss}</green> | <level>{level:8}</level> | "
           "<cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>"
)
logger.add(
    "logs/fingpt_{time:YYYY-MM-DD}.log",
    rotation="00:00",
    retention="30 days",
    level="DEBUG",
    encoding="utf-8"
)


def load_config() -> dict:
    """Load settings from YAML config file."""
    config_path = os.path.join(os.path.dirname(__file__), "config", "settings.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def init_storage(config: dict):
    """Initialize Redis and PostgreSQL connections."""
    from storage.redis_client import RedisClient
    from storage.pg_client import PGClient

    redis_client = RedisClient(
        host=os.getenv("REDIS_HOST", "127.0.0.1"),
        port=int(os.getenv("REDIS_PORT", 6379)),
        password=os.getenv("REDIS_PASSWORD", ""),
        db=int(os.getenv("REDIS_DB", 0)),
    )

    pg_client = PGClient(
        host=os.getenv("PG_HOST", "127.0.0.1"),
        port=int(os.getenv("PG_PORT", 5432)),
        user=os.getenv("PG_USER", "fingpt"),
        password=os.getenv("PG_PASSWORD", "fingpt_password"),
        database=os.getenv("PG_DATABASE", "fingpt_emotion"),
    )

    # Initialize database tables
    migration_path = os.path.join(os.path.dirname(__file__),
                                  "storage", "migrations", "001_init.sql")
    pg_client.init_tables(migration_path)

    return redis_client, pg_client


def init_collectors(config: dict, redis_client):
    """Initialize all news collectors."""
    collectors = {}
    collector_cfg = config.get("collectors", {})

    if collector_cfg.get("akshare", {}).get("enabled", True):
        from collectors.akshare_collector import AKShareCollector
        collectors["akshare"] = AKShareCollector(redis_client=redis_client)

    if collector_cfg.get("tushare", {}).get("enabled", True):
        tushare_token = os.getenv("TUSHARE_TOKEN", "")
        if tushare_token:
            from collectors.tushare_collector import TushareCollector
            collectors["tushare"] = TushareCollector(
                token=tushare_token, redis_client=redis_client
            )
        else:
            logger.warning("TUSHARE_TOKEN not set, skipping Tushare collector")

    if collector_cfg.get("cls", {}).get("enabled", True):
        from collectors.cls_websocket import CLSCollector
        collectors["cls"] = CLSCollector(redis_client=redis_client)

    if collector_cfg.get("sina", {}).get("enabled", True):
        from collectors.sina_rss import SinaCollector
        collectors["sina"] = SinaCollector(redis_client=redis_client)

    if collector_cfg.get("jin10", {}).get("enabled", True):
        from collectors.jin10_websocket import Jin10Collector
        collectors["jin10"] = Jin10Collector(redis_client=redis_client)

    if collector_cfg.get("generic_spider", {}).get("enabled", True):
        from collectors.generic_spider import GenericSpider
        collectors["spider"] = GenericSpider(redis_client=redis_client)

    logger.info(f"Initialized {len(collectors)} collectors: {list(collectors.keys())}")
    return collectors


def init_pipeline(config: dict, redis_client, pg_client):
    """Initialize the news processing pipeline with sentiment models."""
    from pipeline.normalizer import NewsPipeline

    model_cfg = config.get("models", {})
    config_dir = os.path.join(os.path.dirname(__file__), "config")

    enable_sentiment = model_cfg.get("finbert", {}).get("enabled", True)
    enable_deep = model_cfg.get("chatglm", {}).get("enabled", True)

    return NewsPipeline(
        redis_client=redis_client,
        pg_client=pg_client,
        config_dir=config_dir,
        enable_sentiment=enable_sentiment,
        enable_deep=enable_deep,
    )


def init_analytics(config: dict, pg_client, redis_client):
    """Initialize analytics indicators, alert engine, and push notifier."""
    from analytics.indicators import SentimentIndicators
    from push.notifier import PushNotifier
    from push.alert_engine import AlertEngine

    indicators = SentimentIndicators(pg_client, redis_client)

    push_cfg = config.get("push", {})
    notifier = PushNotifier(config=push_cfg)

    alert_engine = AlertEngine(
        pg_client=pg_client,
        redis_client=redis_client,
        notifier=notifier,
        config=push_cfg,
    )

    return indicators, alert_engine, notifier


async def main():
    """Main async entry point."""
    load_dotenv()
    config = load_config()

    logger.info("=" * 60)
    logger.info("FinGPT Emotion - Financial News Sentiment Analysis System")
    logger.info("=" * 60)

    # Initialize storage
    logger.info("Initializing storage...")
    redis_client, pg_client = init_storage(config)

    # Initialize pipeline
    logger.info("Initializing processing pipeline...")
    pipeline = init_pipeline(config, redis_client, pg_client)

    # Initialize collectors
    logger.info("Initializing data collectors...")
    collectors = init_collectors(config, redis_client)

    # Initialize analytics & alerts
    logger.info("Initializing analytics engine...")
    indicators, alert_engine, notifier = init_analytics(
        config, pg_client, redis_client
    )

    # Initialize schedulers
    from scheduler.jobs import CollectionScheduler, AnalyticsScheduler

    collection_scheduler = CollectionScheduler(collectors, pipeline)
    analytics_scheduler = AnalyticsScheduler(
        indicators=indicators,
        alert_engine=alert_engine,
        notifier=notifier,
        config=config.get("scheduler", {}),
    )

    # Initialize strategy prediction module
    strategy_cfg = config.get("strategy_prediction", {})
    if strategy_cfg.get("enabled", False):
        try:
            from 震荡上升策略预测.integration import init_strategy_scheduler
            logger.info("Initializing strategy prediction module...")
            # Strategy scheduler will be registered with analytics scheduler
        except ImportError:
            logger.warning("Strategy prediction module not available")

    # Handle shutdown signals
    shutdown_event = asyncio.Event()

    def signal_handler():
        logger.info("Shutdown signal received...")
        shutdown_event.set()

    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            pass

    # Start all schedulers
    logger.info("Starting data collection...")
    await collection_scheduler.start()

    logger.info("Starting analytics engine...")
    await analytics_scheduler.start()

    # Print status
    logger.info("")
    logger.info("System is running! Press Ctrl+C to stop.")
    logger.info(f"Active collectors: {list(collectors.keys())}")
    logger.info(f"Analytics: aggregation every {config.get('scheduler', {}).get('aggregate_interval_minutes', 30)}min")
    logger.info(f"Alerts: checking every 5min")
    logger.info(f"Daily report: {config.get('scheduler', {}).get('daily_report_time', '15:30')}")
    logger.info(f"Dashboard: streamlit run dashboard/app.py")
    logger.info("")

    # Status reporting loop
    try:
        while not shutdown_event.is_set():
            await asyncio.sleep(60)
            total = 0
            stats = []
            for name in collectors:
                count = redis_client.get_source_count(name)
                total += count
                if count > 0:
                    stats.append(f"{name}={count}")
            if stats:
                logger.info(f"Today's collection: {', '.join(stats)} | Total={total}")
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass

    # Shutdown
    logger.info("Shutting down...")
    await collection_scheduler.stop()
    await analytics_scheduler.stop()
    pg_client.close()
    logger.info("Goodbye!")


if __name__ == "__main__":
    os.makedirs("logs", exist_ok=True)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
