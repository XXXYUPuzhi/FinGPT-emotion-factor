"""
redis_client.py -- Redis wrapper for message queuing, dedup, and live caching.

Provides Redis Streams for the news pipeline, Set-based dedup with TTL,
Hash-based real-time sector sentiment, Sorted-Set keyword rankings,
and daily source-count stats.

Author: Puzhi YU
Date:   February 2026
"""

import json
import time
from typing import Optional

import redis
from loguru import logger


class RedisClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 6379,
                 password: str = "", db: int = 0):
        self.client = redis.Redis(
            host=host, port=port, password=password or None,
            db=db, decode_responses=True
        )
        self._test_connection()

    def _test_connection(self):
        try:
            self.client.ping()
            logger.info("Redis connection established")
        except redis.ConnectionError as e:
            logger.error(f"Redis connection failed: {e}")
            raise

    # ==================== Message Queue (Stream) ====================

    def publish_news(self, stream_name: str, news_data: dict,
                     maxlen: int = 100000) -> str:
        """Publish a news item to Redis Stream."""
        flat = {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
                for k, v in news_data.items()}
        msg_id = self.client.xadd(stream_name, flat, maxlen=maxlen)
        logger.debug(f"Published news {news_data.get('news_id', '?')} to stream, msg_id={msg_id}")
        return msg_id

    def consume_news(self, stream_name: str, consumer_group: str,
                     consumer_name: str, count: int = 10,
                     block_ms: int = 5000) -> list:
        """Consume news from Redis Stream using consumer group."""
        try:
            self.client.xgroup_create(stream_name, consumer_group, id="0", mkstream=True)
        except redis.ResponseError:
            pass  # Group already exists

        messages = self.client.xreadgroup(
            consumer_group, consumer_name,
            {stream_name: ">"}, count=count, block=block_ms
        )
        results = []
        if messages:
            for stream, entries in messages:
                for msg_id, data in entries:
                    parsed = {}
                    for k, v in data.items():
                        try:
                            parsed[k] = json.loads(v)
                        except (json.JSONDecodeError, TypeError):
                            parsed[k] = v
                    results.append({"msg_id": msg_id, "data": parsed})
        return results

    def ack_message(self, stream_name: str, consumer_group: str, msg_id: str):
        """Acknowledge a processed message."""
        self.client.xack(stream_name, consumer_group, msg_id)

    # ==================== Dedup ====================

    def is_duplicate(self, news_id: str, ttl_days: int = 7) -> bool:
        """Check if a news item is duplicate using Set."""
        key = f"dedup:{news_id}"
        if self.client.exists(key):
            return True
        self.client.setex(key, ttl_days * 86400, "1")
        return False

    def is_title_duplicate(self, title_hash: str, ttl_days: int = 7) -> bool:
        """Check title-based dedup."""
        key = f"dedup:title:{title_hash}"
        if self.client.exists(key):
            return True
        self.client.setex(key, ttl_days * 86400, "1")
        return False

    # ==================== Real-time Sentiment Cache ====================

    def incr_sector_sentiment(self, sector_name: str, label: str):
        """Increment sector sentiment count (called per news item).

        Maintains a running tally of positive/neutral/negative per sector
        in a Redis Hash for real-time dashboard use.
        """
        key = "sector_sentiment"
        raw = self.client.hget(key, sector_name)
        if raw:
            data = json.loads(raw)
        else:
            data = {"positive": 0, "neutral": 0, "negative": 0,
                    "score": 0.5, "updated_at": 0}

        if label in ("positive", "neutral", "negative"):
            data[label] = data.get(label, 0) + 1

        total = data["positive"] + data["neutral"] + data["negative"]
        if total > 0:
            data["score"] = round(
                (data["positive"] - data["negative"]) / total * 0.5 + 0.5, 4
            )
        data["updated_at"] = time.time()

        self.client.hset(key, sector_name, json.dumps(data, ensure_ascii=False))

    def update_sector_sentiment(self, sector_name: str, score: float,
                                positive: int, neutral: int, negative: int):
        """Overwrite sector sentiment snapshot (used by aggregation jobs)."""
        key = "sector_sentiment"
        data = json.dumps({
            "score": score, "positive": positive, "neutral": neutral,
            "negative": negative, "updated_at": time.time()
        }, ensure_ascii=False)
        self.client.hset(key, sector_name, data)

    def get_sector_sentiment(self, sector_name: str) -> Optional[dict]:
        """Get real-time sector sentiment."""
        data = self.client.hget("sector_sentiment", sector_name)
        return json.loads(data) if data else None

    def get_all_sector_sentiments(self) -> dict:
        """Get all sector sentiments."""
        raw = self.client.hgetall("sector_sentiment")
        return {k: json.loads(v) for k, v in raw.items()}

    # ==================== Keyword Ranking ====================

    def incr_keyword(self, keyword: str, sentiment: str, increment: int = 1):
        """Increment keyword count in Sorted Set."""
        key = f"keyword_rank:{sentiment}"
        self.client.zincrby(key, increment, keyword)

    def get_top_keywords(self, sentiment: str, top_n: int = 50) -> list:
        """Get top keywords by count."""
        key = f"keyword_rank:{sentiment}"
        return self.client.zrevrange(key, 0, top_n - 1, withscores=True)

    def reset_daily_keywords(self):
        """Reset keyword rankings (call daily)."""
        for sentiment in ["positive", "neutral", "negative"]:
            key = f"keyword_rank:{sentiment}"
            self.client.delete(key)

    # ==================== Strategy Predictions ====================

    def set_strategy_prediction(self, prediction_text: str,
                                ttl_hours: int = 24):
        """Cache strategy prediction result."""
        key = "strategy_prediction:latest"
        self.client.setex(key, ttl_hours * 3600, prediction_text)

    def get_strategy_prediction(self) -> Optional[str]:
        """Get cached strategy prediction."""
        return self.client.get("strategy_prediction:latest")

    def get_all_strategy_predictions(self) -> dict:
        """Get all cached strategy predictions by index."""
        pattern = "strategy_prediction:*"
        keys = self.client.keys(pattern)
        result = {}
        for key in keys:
            val = self.client.get(key)
            if val:
                result[key] = val
        return result

    # ==================== Stats ====================

    def incr_source_count(self, source: str):
        """Increment daily news count per source."""
        key = f"stats:source:{source}:{time.strftime('%Y%m%d')}"
        self.client.incr(key)
        self.client.expire(key, 86400 * 3)

    def get_source_count(self, source: str) -> int:
        key = f"stats:source:{source}:{time.strftime('%Y%m%d')}"
        val = self.client.get(key)
        return int(val) if val else 0
