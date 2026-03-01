"""
akshare_collector.py -- News collector backed by the AKShare library.

Pulls financial headlines from Eastmoney and CCTV Finance.
AKShare wraps many Chinese data APIs into a single pip package,
so this collector needs no API keys.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
from datetime import datetime

import akshare as ak
from loguru import logger

from collectors.base import BaseCollector, NewsItem, CST


class AKShareCollector(BaseCollector):
    """Collect financial news via AKShare library."""

    def __init__(self, redis_client=None):
        super().__init__("akshare", redis_client)
        self._last_ids = {
            "eastmoney": set(),
            "cctv": set(),
        }

    async def fetch(self) -> list[NewsItem]:
        items = []
        tasks_results = await asyncio.gather(
            self._fetch_eastmoney(),
            self._fetch_cctv(),
            return_exceptions=True
        )
        for result in tasks_results:
            if isinstance(result, Exception):
                logger.error(f"[akshare] Sub-task error: {result}")
            elif result:
                items.extend(result)
        return items

    async def _fetch_eastmoney(self) -> list[NewsItem]:
        """Fetch news from Eastmoney via AKShare."""
        items = []
        try:
            loop = asyncio.get_event_loop()
            # stock_news_em returns latest financial news from Eastmoney
            df = await loop.run_in_executor(None, self._get_eastmoney_news)
            if df is None or df.empty:
                return items

            current_ids = set()
            for _, row in df.iterrows():
                title = str(row.get("title", row.get("标题", "")))
                content = str(row.get("content", row.get("内容", "")))
                url = str(row.get("url", row.get("链接", "")))
                pub_time = row.get("datetime", row.get("发布时间", ""))

                if not title:
                    continue

                row_id = f"em_{title[:50]}"
                current_ids.add(row_id)

                if row_id in self._last_ids["eastmoney"]:
                    continue

                published_at = self._parse_time(pub_time)
                item = NewsItem(
                    source="eastmoney",
                    title=title,
                    content=content,
                    url=url,
                    published_at=published_at
                )
                items.append(item)

            self._last_ids["eastmoney"] = current_ids

        except Exception as e:
            logger.error(f"[akshare:eastmoney] Fetch error: {e}")
        return items

    def _get_eastmoney_news(self):
        """Synchronous call to AKShare for Eastmoney news."""
        try:
            # Try multiple AKShare interfaces
            try:
                return ak.stock_news_em(symbol="")
            except Exception:
                pass
            try:
                return ak.news_cctv()
            except Exception:
                pass
            return None
        except Exception:
            return None

    async def _fetch_cctv(self) -> list[NewsItem]:
        """Fetch CCTV Finance news via AKShare."""
        items = []
        try:
            loop = asyncio.get_event_loop()
            df = await loop.run_in_executor(None, self._get_cctv_news)
            if df is None or df.empty:
                return items

            current_ids = set()
            for _, row in df.iterrows():
                title = str(row.get("title", row.get("标题", "")))
                content = str(row.get("content", row.get("内容", "")))
                url = str(row.get("url", row.get("链接", "")))

                if not title:
                    continue

                row_id = f"cctv_{title[:50]}"
                current_ids.add(row_id)
                if row_id in self._last_ids["cctv"]:
                    continue

                item = NewsItem(
                    source="cctv",
                    title=title,
                    content=content,
                    url=url
                )
                items.append(item)

            self._last_ids["cctv"] = current_ids

        except Exception as e:
            logger.error(f"[akshare:cctv] Fetch error: {e}")
        return items

    def _get_cctv_news(self):
        try:
            date_str = datetime.now().strftime("%Y%m%d")
            return ak.news_cctv(date=date_str)
        except Exception:
            return None

    def _parse_time(self, time_str) -> datetime:
        if not time_str or str(time_str) == "nan":
            return datetime.now(CST)
        time_str = str(time_str)
        for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y%m%d%H%M%S"]:
            try:
                dt = datetime.strptime(time_str, fmt)
                return dt.replace(tzinfo=CST)
            except ValueError:
                continue
        return datetime.now(CST)
