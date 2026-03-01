"""
jin10_websocket.py -- Jin10 (jin10.com) real-time flash-news collector.

Jin10 is a popular Chinese financial data terminal. This module
polls their flash API for the latest market headlines and strips
any embedded HTML before yielding NewsItem objects.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
from datetime import datetime

import aiohttp
from loguru import logger

from collectors.base import BaseCollector, NewsItem, CST


class Jin10Collector(BaseCollector):
    """Collect real-time flash news from Jin10."""

    FLASH_URL = "https://www.jin10.com/flash_newest.js"
    API_URL = "https://reference.jin10.com/flash"

    def __init__(self, redis_client=None):
        super().__init__("jin10", redis_client)
        self._seen_ids = set()
        self._session = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 Chrome/120.0.0.0",
                    "Referer": "https://www.jin10.com/",
                    "x-app-id": "bVBF4FyRTn5NJF5n",
                    "x-version": "1.0.0",
                }
            )
        return self._session

    async def fetch(self) -> list[NewsItem]:
        items = []
        try:
            session = await self._get_session()
            params = {
                "channel": "-8200",
                "vip": "1",
                "max_time": "",
            }
            async with session.get(self.API_URL, params=params,
                                   timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    logger.warning(f"[jin10] HTTP {resp.status}")
                    return items
                data = await resp.json()

            flash_list = data.get("data", [])
            for flash in flash_list:
                fid = str(flash.get("id", ""))
                if fid in self._seen_ids:
                    continue

                # Jin10 flash content is in 'data' field with HTML tags
                content_data = flash.get("data", {})
                if isinstance(content_data, str):
                    content = content_data
                elif isinstance(content_data, dict):
                    content = content_data.get("content", "")
                else:
                    content = str(content_data)

                # Strip HTML tags
                import re
                content = re.sub(r"<[^>]+>", "", content).strip()
                if not content:
                    continue

                title = content[:100]
                time_str = flash.get("time", "")
                published_at = self._parse_time(time_str)

                news = NewsItem(
                    source="jin10",
                    title=title,
                    content=content,
                    url=f"https://www.jin10.com/flash_detail/{fid}" if fid else "",
                    published_at=published_at
                )
                items.append(news)
                self._seen_ids.add(fid)

            if len(self._seen_ids) > 10000:
                self._seen_ids = set(list(self._seen_ids)[-5000:])

        except asyncio.TimeoutError:
            logger.warning("[jin10] Request timeout")
        except Exception as e:
            logger.error(f"[jin10] Fetch error: {e}")
        return items

    def _parse_time(self, time_str) -> datetime:
        if not time_str:
            return datetime.now(CST)
        for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]:
            try:
                dt = datetime.strptime(str(time_str), fmt)
                return dt.replace(tzinfo=CST)
            except ValueError:
                continue
        return datetime.now(CST)

    async def stop(self):
        if self._session and not self._session.closed:
            await self._session.close()
        await super().stop()
