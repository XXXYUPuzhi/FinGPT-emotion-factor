"""
cls_websocket.py -- Cailianshe (cls.cn) flash-news collector via HTTP polling.

CLS is the fastest financial newswire in China. This collector
hits their public telegraph API every few seconds to grab new
flash items. Multiple endpoint URLs are tried as fallback.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
import time
from datetime import datetime

import aiohttp
from loguru import logger

from collectors.base import BaseCollector, NewsItem, CST


class CLSCollector(BaseCollector):
    """Collect CLS telegraph (financial flash news)."""

    # CLS public telegraph API (multiple endpoints for fallback)
    TELEGRAPH_URLS = [
        "https://www.cls.cn/v1/roll/get_roll_list",
        "https://www.cls.cn/nodeapi/updateTelegraph",
        "https://www.cls.cn/api/sw?app=CailianpressWeb&os=web&sv=8.4.6",
    ]

    def __init__(self, redis_client=None):
        super().__init__("cls", redis_client)
        self._last_time = int(time.time())
        self._seen_ids = set()
        self._session = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 Chrome/120.0.0.0",
                    "Referer": "https://www.cls.cn/telegraph",
                }
            )
        return self._session

    async def fetch(self) -> list[NewsItem]:
        items = []
        try:
            session = await self._get_session()
            params = {
                "app": "CailianpressWeb",
                "os": "web",
                "rn": "20",
                "lastTime": str(self._last_time),
            }
            # Try multiple URLs
            data = None
            for url in self.TELEGRAPH_URLS:
                try:
                    async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            break
                except Exception:
                    continue

            if not data:
                return items

            roll_data = (data.get("data", {}).get("roll_data", [])
                        or data.get("data", {}).get("roll_list", [])
                        or data.get("data", []))
            if not roll_data:
                return items

            for item_data in roll_data:
                tid = str(item_data.get("id", ""))
                if tid in self._seen_ids:
                    continue

                title = item_data.get("title", "")
                content = item_data.get("content", "")
                # CLS telegraph often has content in 'brief' or 'content'
                brief = item_data.get("brief", "")
                if not title and brief:
                    title = brief[:100]
                if not title and content:
                    title = content[:100]
                if not title:
                    continue

                ctime = item_data.get("ctime", 0)
                published_at = datetime.fromtimestamp(ctime, tz=CST) if ctime else datetime.now(CST)

                news = NewsItem(
                    source="cls",
                    title=title,
                    content=content or brief,
                    url=f"https://www.cls.cn/detail/{tid}" if tid else "",
                    published_at=published_at
                )
                items.append(news)
                self._seen_ids.add(tid)

                if ctime and ctime > self._last_time:
                    self._last_time = ctime

            # Limit memory usage of seen IDs
            if len(self._seen_ids) > 10000:
                self._seen_ids = set(list(self._seen_ids)[-5000:])

        except asyncio.TimeoutError:
            logger.warning("[cls] Request timeout")
        except Exception as e:
            logger.error(f"[cls] Fetch error: {e}")
        return items

    async def stop(self):
        if self._session and not self._session.closed:
            await self._session.close()
        await super().stop()
