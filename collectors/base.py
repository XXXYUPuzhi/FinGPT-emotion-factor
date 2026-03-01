"""
base.py -- Base class and shared data structures for news collectors.

Defines NewsItem (the standard news record) and BaseCollector
(abstract base with built-in dedup via Redis).

Author: Puzhi YU
Date:   February 2026
"""

import hashlib
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone, timedelta
from typing import Optional

from loguru import logger

CST = timezone(timedelta(hours=8))


class NewsItem:
    """Standardized news data structure."""

    def __init__(self, source: str, title: str, content: str = "",
                 url: str = "", published_at: datetime = None):
        self.news_id = str(uuid.uuid4())
        self.source = source
        self.title = title.strip()
        self.content = content.strip()
        self.url = url
        self.published_at = published_at or datetime.now(CST)
        self.collected_at = datetime.now(CST)

    def to_dict(self) -> dict:
        return {
            "news_id": self.news_id,
            "source": self.source,
            "title": self.title,
            "content": self.content,
            "url": self.url,
            "published_at": self.published_at.isoformat(),
            "collected_at": self.collected_at.isoformat(),
        }

    def title_hash(self) -> str:
        """Generate a hash of the title for dedup."""
        return hashlib.md5(self.title.encode("utf-8")).hexdigest()

    def __repr__(self):
        return f"<NewsItem [{self.source}] {self.title[:40]}...>"


class BaseCollector(ABC):
    """Abstract base class for news collectors."""

    def __init__(self, name: str, redis_client=None):
        self.name = name
        self.redis = redis_client
        self.running = False
        self.collected_count = 0
        logger.info(f"Collector [{self.name}] initialized")

    @abstractmethod
    async def fetch(self) -> list[NewsItem]:
        """Fetch news items from the source. Must be implemented by subclasses."""
        pass

    async def collect(self) -> list[NewsItem]:
        """Fetch, dedup, and return new items."""
        try:
            items = await self.fetch()
            new_items = []
            for item in items:
                if self.redis and self.redis.is_duplicate(item.news_id):
                    continue
                if self.redis and self.redis.is_title_duplicate(item.title_hash()):
                    logger.debug(f"[{self.name}] Skipped duplicate: {item.title[:30]}")
                    continue
                new_items.append(item)

            if new_items:
                self.collected_count += len(new_items)
                logger.info(f"[{self.name}] Collected {len(new_items)} new items "
                           f"(total: {self.collected_count})")
            return new_items

        except Exception as e:
            logger.error(f"[{self.name}] Collection error: {e}")
            return []

    async def start(self):
        """Start the collector (for WebSocket-based collectors)."""
        self.running = True
        logger.info(f"Collector [{self.name}] started")

    async def stop(self):
        """Stop the collector."""
        self.running = False
        logger.info(f"Collector [{self.name}] stopped")
