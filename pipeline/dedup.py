"""
dedup.py -- News deduplication using title hashing and Redis.

Provides two-level dedup: exact match on news_id, and exact match
on a normalized title hash. Both are backed by Redis with a
configurable TTL.

Author: Puzhi YU
Date:   February 2026
"""

import hashlib
from difflib import SequenceMatcher

from loguru import logger


def compute_title_hash(title: str) -> str:
    """Compute MD5 hash of normalized title."""
    normalized = title.strip().lower()
    return hashlib.md5(normalized.encode("utf-8")).hexdigest()


def compute_content_hash(content: str) -> str:
    """Compute MD5 hash of first 200 chars of content."""
    normalized = content.strip()[:200].lower()
    return hashlib.md5(normalized.encode("utf-8")).hexdigest()


def title_similarity(title1: str, title2: str) -> float:
    """Compute string similarity between two titles."""
    return SequenceMatcher(None, title1, title2).ratio()


class DedupFilter:
    """Deduplication filter using Redis backend."""

    def __init__(self, redis_client, similarity_threshold: float = 0.85,
                 ttl_days: int = 7):
        self.redis = redis_client
        self.threshold = similarity_threshold
        self.ttl_days = ttl_days

    def is_duplicate(self, news_id: str, title: str) -> bool:
        """Check if a news item is duplicate.

        Uses two-level dedup:
        1. Exact match on news_id
        2. Exact match on title hash
        """
        # Level 1: news_id
        if self.redis.is_duplicate(news_id, self.ttl_days):
            return True

        # Level 2: title hash
        title_hash = compute_title_hash(title)
        if self.redis.is_title_duplicate(title_hash, self.ttl_days):
            logger.debug(f"Title duplicate detected: {title[:40]}...")
            return True

        return False
