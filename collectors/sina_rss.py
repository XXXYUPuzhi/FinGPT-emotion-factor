"""
sina_rss.py -- Sina Finance rolling-news collector via their public API.

Collects from three feeds in parallel: top financial news,
stock-specific news, and macroeconomic news.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
import json
import re
from datetime import datetime

import aiohttp
from loguru import logger

from collectors.base import BaseCollector, NewsItem, CST


class SinaCollector(BaseCollector):
    """Collect news from Sina Finance API."""

    # Sina Finance rolling news API
    ROLL_API = "https://feed.mix.sina.com.cn/api/roll/get"
    FEEDS = {
        "finance_top": {"pageid": "153", "lid": "2516"},  # top financial news
        "stock": {"pageid": "155", "lid": "2520"},         # stock market
        "macro": {"pageid": "153", "lid": "2517"},         # macro economics
    }

    def __init__(self, redis_client=None):
        super().__init__("sina", redis_client)
        self._seen_ids = set()
        self._session = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 Chrome/120.0.0.0",
                }
            )
        return self._session

    async def fetch(self) -> list[NewsItem]:
        items = []
        session = await self._get_session()
        tasks = [self._fetch_feed(session, name, params)
                 for name, params in self.FEEDS.items()]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"[sina] Feed error: {result}")
            elif result:
                items.extend(result)
        return items

    async def _fetch_feed(self, session: aiohttp.ClientSession,
                          feed_name: str, params: dict) -> list[NewsItem]:
        items = []
        try:
            query = {
                **params,
                "k": "",
                "num": "30",
                "page": "1",
                "r": "0.1",
            }
            async with session.get(self.ROLL_API, params=query,
                                   timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    return items
                text = await resp.text()

            # Sina returns JSONP-like response, extract JSON
            json_str = self._extract_json(text)
            if not json_str:
                return items

            data = json.loads(json_str)
            news_list = data.get("result", {}).get("data", [])

            for item_data in news_list:
                oid = str(item_data.get("oid", item_data.get("docid", "")))
                if oid in self._seen_ids:
                    continue

                title = item_data.get("title", "")
                if not title:
                    continue

                intro = item_data.get("intro", "")
                url = item_data.get("url", item_data.get("link", ""))
                ctime = item_data.get("ctime", item_data.get("createtime", ""))
                published_at = self._parse_time(ctime)

                news = NewsItem(
                    source="sina",
                    title=title,
                    content=intro,
                    url=url,
                    published_at=published_at
                )
                items.append(news)
                self._seen_ids.add(oid)

            if len(self._seen_ids) > 10000:
                self._seen_ids = set(list(self._seen_ids)[-5000:])

        except Exception as e:
            logger.error(f"[sina:{feed_name}] Error: {e}")
        return items

    def _extract_json(self, text: str) -> str:
        """Extract JSON from potential JSONP callback wrapper."""
        text = text.strip()
        if text.startswith("{"):
            return text
        # Try to extract JSON from callback(...)
        match = re.search(r"\{.*\}", text, re.DOTALL)
        return match.group(0) if match else ""

    def _parse_time(self, time_str) -> datetime:
        if not time_str:
            return datetime.now(CST)
        time_str = str(time_str)
        # Unix timestamp
        if time_str.isdigit() and len(time_str) == 10:
            return datetime.fromtimestamp(int(time_str), tz=CST)
        for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%m月%d日 %H:%M"]:
            try:
                dt = datetime.strptime(time_str, fmt)
                if dt.year == 1900:
                    dt = dt.replace(year=datetime.now().year)
                return dt.replace(tzinfo=CST)
            except ValueError:
                continue
        return datetime.now(CST)

    async def stop(self):
        if self._session and not self._session.closed:
            await self._session.close()
        await super().stop()
