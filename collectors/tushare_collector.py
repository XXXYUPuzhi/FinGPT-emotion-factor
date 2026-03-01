"""
tushare_collector.py -- News collector using the Tushare Pro API.

Requires a valid Tushare Pro token (set via TUSHARE_TOKEN env var).
Falls back to the major_news endpoint when the primary API needs
higher-tier privileges.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
from datetime import datetime

from loguru import logger

from collectors.base import BaseCollector, NewsItem, CST


class TushareCollector(BaseCollector):
    """Collect financial news via Tushare Pro API."""

    def __init__(self, token: str, redis_client=None):
        super().__init__("tushare", redis_client)
        self.token = token
        self.pro = None
        self._last_ids = set()
        self._init_api()

    def _init_api(self):
        try:
            import tushare as ts
            ts.set_token(self.token)
            self.pro = ts.pro_api()
            logger.info("[tushare] API initialized")
        except Exception as e:
            logger.error(f"[tushare] API init failed: {e}")

    async def fetch(self) -> list[NewsItem]:
        items = []
        if not self.pro:
            return items

        try:
            loop = asyncio.get_event_loop()
            items = await loop.run_in_executor(None, self._fetch_sync)
        except Exception as e:
            logger.error(f"[tushare] Fetch error: {e}")
        return items

    def _fetch_sync(self) -> list[NewsItem]:
        items = []
        try:
            # Tushare major news
            df = self.pro.news(src="sina", fields="datetime,title,content,channels")
            if df is None or df.empty:
                return items

            current_ids = set()
            for _, row in df.iterrows():
                title = str(row.get("title", ""))
                if not title:
                    continue

                row_id = f"ts_{title[:50]}"
                current_ids.add(row_id)
                if row_id in self._last_ids:
                    continue

                content = str(row.get("content", ""))
                pub_time = str(row.get("datetime", ""))
                published_at = self._parse_time(pub_time)

                item = NewsItem(
                    source="tushare",
                    title=title,
                    content=content,
                    published_at=published_at
                )
                items.append(item)

            self._last_ids = current_ids

        except Exception as e:
            logger.warning(f"[tushare] News API error (may need higher privilege): {e}")
            # Fall back to major news
            try:
                df = self.pro.major_news(src="10jqka",
                                          fields="title,content,pub_time")
                if df is not None and not df.empty:
                    for _, row in df.head(20).iterrows():
                        title = str(row.get("title", ""))
                        if not title:
                            continue
                        item = NewsItem(
                            source="tushare",
                            title=title,
                            content=str(row.get("content", "")),
                        )
                        items.append(item)
            except Exception as e2:
                logger.warning(f"[tushare] Fallback also failed: {e2}")

        return items

    def _parse_time(self, time_str) -> datetime:
        if not time_str or time_str == "nan":
            return datetime.now(CST)
        for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]:
            try:
                dt = datetime.strptime(time_str, fmt)
                return dt.replace(tzinfo=CST)
            except ValueError:
                continue
        return datetime.now(CST)
