"""
push_report_now.py -- One-off script to generate and push a daily report immediately.

Connects to PostgreSQL / Redis, builds the sentiment summary,
and sends it to WeChat via the configured push channels.

Author: Puzhi YU
Date:   February 2026
"""
import sys
import os

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from storage.pg_client import PGClient
from storage.redis_client import RedisClient
from analytics.indicators import SentimentIndicators
from push.notifier import PushNotifier

pg = PGClient(
    host=os.getenv("PG_HOST", "127.0.0.1"),
    port=int(os.getenv("PG_PORT", 5432)),
    user=os.getenv("PG_USER", "fingpt"),
    password=os.getenv("PG_PASSWORD", "fingpt_password"),
    database=os.getenv("PG_DATABASE", "fingpt_emotion"),
)
redis_client = RedisClient(
    host=os.getenv("REDIS_HOST", "127.0.0.1"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    password=os.getenv("REDIS_PASSWORD", ""),
)

indicators = SentimentIndicators(pg, redis_client)
notifier = PushNotifier()

# Generate and push report
print("Generating daily report...")
report = indicators.generate_daily_report()
print(report)
print("\n--- Pushing to WeChat ---")
result = notifier.push_daily_report(report)
print(f"Push result: {result}")

pg.close()
