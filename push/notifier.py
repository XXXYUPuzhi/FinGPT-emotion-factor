"""
notifier.py -- WeChat push notifications via ServerChan and PushPlus.

Sends alerts and daily reports to WeChat. Supports two channels:
  - ServerChan (Server Jiang): free tier, 5 pushes/day
  - PushPlus: supports group broadcast via topic codes, 200/day

Daily counters auto-reset at midnight. Tokens are read from env vars.

Author: Puzhi YU
Date:   February 2026
"""

import os
import time
from datetime import date

import requests
from loguru import logger


class PushNotifier:
    """Sends alerts and reports to WeChat via ServerChan / PushPlus."""

    SERVERCHAN_URL = "https://sctapi.ftqq.com/{key}.send"
    PUSHPLUS_URL = "https://www.pushplus.plus/send"

    def __init__(self, config: dict = None):
        config = config or {}
        self.serverchan_key = os.getenv("SERVERCHAN_KEY", "")
        self.pushplus_token = os.getenv("PUSHPLUS_TOKEN", "")
        self.pushplus_topic = os.getenv("PUSHPLUS_TOPIC", "")

        self.serverchan_enabled = (
            config.get("serverchan", {}).get("enabled", True)
            and bool(self.serverchan_key)
            and not self.serverchan_key.startswith("your_")
        )
        self.pushplus_enabled = (
            config.get("pushplus", {}).get("enabled", True)
            and bool(self.pushplus_token)
            and not self.pushplus_token.startswith("your_")
        )

        self.serverchan_max_daily = config.get("serverchan", {}).get("max_daily", 5)
        self.pushplus_max_daily = config.get("pushplus", {}).get("max_daily", 200)

        # Daily counters
        self._daily_counts = {"serverchan": 0, "pushplus": 0}
        self._count_date = date.today()

        channels = []
        if self.serverchan_enabled:
            channels.append("ServerChan")
        if self.pushplus_enabled:
            channels.append("PushPlus")
        logger.info(f"PushNotifier initialized: {channels or ['none']}")

    def _reset_daily_if_needed(self):
        today = date.today()
        if self._count_date != today:
            self._daily_counts = {"serverchan": 0, "pushplus": 0}
            self._count_date = today

    def push(self, title: str, content: str, channel: str = "auto") -> bool:
        """Push a message. Returns True if at least one channel succeeded.

        Args:
            title: Short title (max 100 chars for ServerChan).
            content: Message body (Markdown supported).
            channel: "serverchan", "pushplus", or "auto" (tries both).
        """
        self._reset_daily_if_needed()
        success = False

        if channel in ("auto", "serverchan") and self.serverchan_enabled:
            if self._daily_counts["serverchan"] < self.serverchan_max_daily:
                if self._push_serverchan(title, content):
                    success = True

        if channel in ("auto", "pushplus") and self.pushplus_enabled:
            if self._daily_counts["pushplus"] < self.pushplus_max_daily:
                if self._push_pushplus(title, content):
                    success = True

        if not success:
            logger.warning(f"Push failed or no channel available: {title[:50]}")
        return success

    def _push_serverchan(self, title: str, content: str) -> bool:
        """Send via ServerChan."""
        url = self.SERVERCHAN_URL.format(key=self.serverchan_key)
        try:
            resp = requests.post(url, json={
                "title": title[:100],
                "desp": content,
            }, timeout=10)
            data = resp.json()
            if data.get("code") == 0:
                self._daily_counts["serverchan"] += 1
                logger.info(f"[ServerChan] Pushed: {title[:50]}... "
                           f"({self._daily_counts['serverchan']}/{self.serverchan_max_daily})")
                return True
            else:
                logger.warning(f"[ServerChan] Failed: {data}")
                return False
        except Exception as e:
            logger.error(f"[ServerChan] Error: {e}")
            return False

    def _push_pushplus(self, title: str, content: str) -> bool:
        """Send via PushPlus (supports one-to-many via topic)."""
        try:
            payload = {
                "token": self.pushplus_token,
                "title": title[:100],
                "content": content,
                "template": "markdown",
            }
            # Broadcast to group via topic code
            if self.pushplus_topic:
                payload["topic"] = self.pushplus_topic
            resp = requests.post(self.PUSHPLUS_URL, json=payload, timeout=10)
            data = resp.json()
            if data.get("code") == 200:
                self._daily_counts["pushplus"] += 1
                logger.info(f"[PushPlus] Pushed: {title[:50]}... "
                           f"({self._daily_counts['pushplus']}/{self.pushplus_max_daily})")
                return True
            else:
                logger.warning(f"[PushPlus] Failed: {data}")
                return False
        except Exception as e:
            logger.error(f"[PushPlus] Error: {e}")
            return False

    def push_alert(self, alert: dict) -> bool:
        """Push an alert with formatted content."""
        level_emoji = {
            "critical": "[!!!]", "warning": "[!!]", "info": "[i]"
        }
        prefix = level_emoji.get(alert.get("alert_level", "info"), "[i]")
        title = f"{prefix} {alert['title'][:80]}"

        lines = [
            f"**Alert Level**: {alert.get('alert_level', 'info').upper()}",
            f"**Type**: {alert.get('alert_type', 'unknown')}",
            "",
            alert.get("detail", ""),
        ]
        if alert.get("related_sectors"):
            lines.append(f"\n**Sectors**: {', '.join(alert['related_sectors'])}")
        if alert.get("related_stocks"):
            lines.append(f"**Stocks**: {', '.join(alert['related_stocks'])}")

        content = "\n".join(lines)
        return self.push(title, content)

    def push_daily_report(self, report_md: str) -> bool:
        """Push daily sentiment report."""
        title = f"FinGPT Daily Report - {date.today().strftime('%m/%d')}"
        return self.push(title, report_md)
