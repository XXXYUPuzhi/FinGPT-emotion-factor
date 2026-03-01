"""
generic_spider.py -- Generic HTML spider for major securities newspapers.

Pre-configured targets: Securities Times (stcn), China Securities Journal
(cs.com.cn), and Shanghai Securities News (cnstock). Each target is
defined by a URL plus CSS selectors, making it easy to add new sites.

Author: Puzhi YU
Date:   February 2026
"""

import asyncio
from datetime import datetime
from typing import Optional

import aiohttp
from bs4 import BeautifulSoup
from loguru import logger

from collectors.base import BaseCollector, NewsItem, CST


class SpiderTarget:
    """Configuration for a single spider target."""
    def __init__(self, name: str, base_url: str, list_url: str,
                 title_selector: str, link_selector: str,
                 time_selector: str = None, encoding: str = "utf-8"):
        self.name = name
        self.base_url = base_url
        self.list_url = list_url
        self.title_selector = title_selector
        self.link_selector = link_selector
        self.time_selector = time_selector
        self.encoding = encoding


# Pre-configured targets for major Chinese financial newspapers/portals
SPIDER_TARGETS = [
    SpiderTarget(
        name="stcn",
        base_url="https://www.stcn.com",
        list_url="https://www.stcn.com/article/list/kx.html",
        title_selector="a.tit",
        link_selector="a.tit",
        encoding="utf-8",
    ),
    SpiderTarget(
        name="cs_com",
        base_url="https://www.cs.com.cn",
        list_url="https://www.cs.com.cn/sylm/jsbd/",
        title_selector="ul.newslist li a",
        link_selector="ul.newslist li a",
        encoding="utf-8",
    ),
    SpiderTarget(
        name="cnstock",
        base_url="https://www.cnstock.com",
        list_url="https://www.cnstock.com/v_news/sns_bwkx/",
        title_selector=".newslist li a",
        link_selector=".newslist li a",
        encoding="utf-8",
    ),
]


class GenericSpider(BaseCollector):
    """Generic web spider that scrapes news from configured targets."""

    def __init__(self, targets: list[SpiderTarget] = None, redis_client=None):
        super().__init__("spider", redis_client)
        self.targets = targets or SPIDER_TARGETS
        self._seen_urls = set()
        self._session = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 Chrome/120.0.0.0",
                },
                timeout=aiohttp.ClientTimeout(total=15)
            )
        return self._session

    async def fetch(self) -> list[NewsItem]:
        items = []
        session = await self._get_session()
        tasks = [self._fetch_target(session, target) for target in self.targets]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"[spider] Target error: {result}")
            elif result:
                items.extend(result)
        return items

    async def _fetch_target(self, session: aiohttp.ClientSession,
                            target: SpiderTarget) -> list[NewsItem]:
        items = []
        try:
            async with session.get(target.list_url) as resp:
                if resp.status != 200:
                    logger.warning(f"[spider:{target.name}] HTTP {resp.status}")
                    return items
                html = await resp.text(encoding=target.encoding, errors="replace")

            soup = BeautifulSoup(html, "lxml")
            links = soup.select(target.link_selector)

            for link in links[:20]:
                title = link.get_text(strip=True)
                href = link.get("href", "")

                if not title or len(title) < 5:
                    continue

                # Resolve relative URLs
                if href and not href.startswith("http"):
                    if href.startswith("/"):
                        href = target.base_url + href
                    else:
                        href = target.base_url + "/" + href

                if href in self._seen_urls:
                    continue

                news = NewsItem(
                    source=target.name,
                    title=title,
                    content="",
                    url=href
                )
                items.append(news)
                if href:
                    self._seen_urls.add(href)

            if len(self._seen_urls) > 10000:
                self._seen_urls = set(list(self._seen_urls)[-5000:])

        except Exception as e:
            logger.error(f"[spider:{target.name}] Error: {e}")
        return items

    async def stop(self):
        if self._session and not self._session.closed:
            await self._session.close()
        await super().stop()
