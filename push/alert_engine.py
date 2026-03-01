"""
alert_engine.py -- Rule-based alert engine for real-time sentiment monitoring.

Evaluates four rule types on a periodic schedule:
  - Sector sentiment surge (rapid shift vs 24h average)
  - Multi-source negative coverage (N+ sources on same topic)
  - Single-stock negative pileup (N+ negative mentions in 4h)
  - Overall sentiment drop (sharp decline in recent window)

Triggered alerts are persisted to PostgreSQL and pushed via WeChat.

Author: Puzhi YU
Date:   February 2026
"""

from datetime import datetime, timedelta

from loguru import logger


class AlertEngine:
    """Evaluates alert rules and triggers push notifications."""

    def __init__(self, pg_client, redis_client, notifier, config: dict = None):
        self.pg = pg_client
        self.redis = redis_client
        self.notifier = notifier

        rules = (config or {}).get("alert_rules", {})
        self.sector_surge_sigma = rules.get("sector_surge_sigma", 2.0)
        self.multi_source_count = rules.get("multi_source_count", 3)
        self.multi_source_window = rules.get("multi_source_window_minutes", 30)
        self.stock_negative_threshold = rules.get("stock_negative_threshold", 5)
        self.sentiment_drop_threshold = rules.get("sentiment_drop_threshold", 0.3)
        self.sentiment_drop_window = rules.get("sentiment_drop_window_minutes", 30)

        logger.info("AlertEngine initialized")

    def check_all_rules(self):
        """Run all alert rules. Called periodically by scheduler."""
        alerts = []
        alerts.extend(self._check_sector_surge())
        alerts.extend(self._check_multi_source())
        alerts.extend(self._check_stock_negative())
        alerts.extend(self._check_sentiment_drop())

        for alert in alerts:
            try:
                # Persist alert
                alert_id = self.pg.insert_alert(alert)
                if alert_id and self.notifier:
                    if self.notifier.push_alert(alert):
                        self.pg.mark_alert_pushed(alert_id, "auto")
            except Exception as e:
                logger.error(f"Alert processing error: {e}")

        if alerts:
            logger.info(f"AlertEngine triggered {len(alerts)} alert(s)")
        return alerts

    def _check_sector_surge(self) -> list[dict]:
        """Alert if a sector's sentiment changes rapidly."""
        now = datetime.now()
        recent_start = now - timedelta(minutes=30)
        hist_start = now - timedelta(hours=24)

        recent_sql = """
        SELECT ne.entity_value AS sector,
               COUNT(*) FILTER (WHERE sr.label = 'positive') AS pos,
               COUNT(*) FILTER (WHERE sr.label = 'negative') AS neg,
               COUNT(*) AS total
        FROM news_entities ne
        JOIN sentiment_results sr ON ne.news_id = sr.news_id
        JOIN news n ON ne.news_id = n.news_id
        WHERE ne.entity_type = 'sector'
          AND n.published_at >= %(start)s
        GROUP BY ne.entity_value
        HAVING COUNT(*) >= 3
        """
        recent = self.pg.fetchall(recent_sql, {"start": recent_start})

        hist_sql = """
        SELECT ne.entity_value AS sector,
               COUNT(*) FILTER (WHERE sr.label = 'positive') AS pos,
               COUNT(*) FILTER (WHERE sr.label = 'negative') AS neg,
               COUNT(*) AS total
        FROM news_entities ne
        JOIN sentiment_results sr ON ne.news_id = sr.news_id
        JOIN news n ON ne.news_id = n.news_id
        WHERE ne.entity_type = 'sector'
          AND n.published_at BETWEEN %(hist_start)s AND %(recent_start)s
        GROUP BY ne.entity_value
        """
        hist_rows = self.pg.fetchall(hist_sql, {
            "hist_start": hist_start, "recent_start": recent_start,
        })
        hist_map = {r["sector"]: r for r in hist_rows}

        alerts = []
        for r in recent:
            sector = r["sector"]
            t = r["total"] or 1
            recent_score = (r["pos"] - r["neg"]) / t
            hist = hist_map.get(sector)
            if not hist or (hist["total"] or 0) < 5:
                continue
            ht = hist["total"] or 1
            hist_score = (hist["pos"] - hist["neg"]) / ht
            deviation = recent_score - hist_score

            if abs(deviation) > self.sector_surge_sigma * 0.3:
                direction = "positive surge" if deviation > 0 else "negative surge"
                alerts.append({
                    "alert_type": "sector_surge",
                    "alert_level": "warning",
                    "title": f"Sector sentiment {direction}: {sector}",
                    "detail": (
                        f"Sector **{sector}** sentiment shifted from "
                        f"{hist_score:+.2f} to {recent_score:+.2f} "
                        f"(deviation: {deviation:+.2f}) in the last 30 minutes.\n\n"
                        f"Recent: +{r['pos']}/-{r['neg']} ({r['total']} news)\n"
                        f"Historical: +{hist['pos']}/-{hist['neg']} ({hist['total']} news)"
                    ),
                    "related_sectors": [sector],
                    "related_stocks": [],
                })
        return alerts

    def _check_multi_source(self) -> list[dict]:
        """Alert if multiple sources report similar negative news."""
        now = datetime.now()
        start = now - timedelta(minutes=self.multi_source_window)

        sql = """
        SELECT n.title, n.source, sr.label
        FROM news n
        JOIN sentiment_results sr ON n.news_id = sr.news_id
        WHERE n.published_at >= %(start)s
          AND sr.label = 'negative'
          AND n.priority IN ('P0', 'P1')
        ORDER BY n.published_at DESC
        """
        rows = self.pg.fetchall(sql, {"start": start})

        if len(rows) < self.multi_source_count:
            return []

        # Group by rough topic (first 20 chars of title)
        topic_sources = {}
        for r in rows:
            key = r["title"][:20]
            if key not in topic_sources:
                topic_sources[key] = {"sources": set(), "titles": []}
            topic_sources[key]["sources"].add(r["source"])
            topic_sources[key]["titles"].append(r["title"])

        alerts = []
        for key, data in topic_sources.items():
            if len(data["sources"]) >= self.multi_source_count:
                alerts.append({
                    "alert_type": "multi_source_negative",
                    "alert_level": "critical",
                    "title": f"Multi-source negative: {data['titles'][0][:50]}...",
                    "detail": (
                        f"**{len(data['sources'])} sources** reporting negative news "
                        f"within {self.multi_source_window} minutes:\n\n"
                        + "\n".join(f"- [{s}] {t}" for s, t in
                                   zip(data["sources"], data["titles"][:5]))
                    ),
                    "related_sectors": [],
                    "related_stocks": [],
                })
        return alerts

    def _check_stock_negative(self) -> list[dict]:
        """Alert if a specific stock receives N+ negative mentions."""
        now = datetime.now()
        start = now - timedelta(hours=4)

        sql = """
        SELECT ne.entity_value AS stock, ne.stock_code,
               COUNT(*) AS neg_count
        FROM news_entities ne
        JOIN sentiment_results sr ON ne.news_id = sr.news_id
        JOIN news n ON ne.news_id = n.news_id
        WHERE ne.entity_type = 'company'
          AND sr.label = 'negative'
          AND n.published_at >= %(start)s
        GROUP BY ne.entity_value, ne.stock_code
        HAVING COUNT(*) >= %(threshold)s
        ORDER BY neg_count DESC
        """
        rows = self.pg.fetchall(sql, {
            "start": start, "threshold": self.stock_negative_threshold,
        })

        alerts = []
        for r in rows:
            stock_info = r["stock"]
            if r["stock_code"]:
                stock_info += f" ({r['stock_code']})"
            alerts.append({
                "alert_type": "stock_negative",
                "alert_level": "warning",
                "title": f"Stock negative alert: {stock_info}",
                "detail": (
                    f"**{stock_info}** received **{r['neg_count']}** negative "
                    f"mentions in the past 4 hours.\n\n"
                    f"Threshold: {self.stock_negative_threshold}"
                ),
                "related_sectors": [],
                "related_stocks": [r["stock"] + (f"({r['stock_code']})"
                                                 if r["stock_code"] else "")],
            })
        return alerts

    def _check_sentiment_drop(self) -> list[dict]:
        """Alert if overall sentiment drops sharply in recent window."""
        now = datetime.now()
        recent_start = now - timedelta(minutes=self.sentiment_drop_window)
        prev_start = recent_start - timedelta(minutes=self.sentiment_drop_window)

        def get_score(start_t, end_t):
            sql = """
            SELECT COUNT(*) FILTER (WHERE sr.label = 'positive') AS pos,
                   COUNT(*) FILTER (WHERE sr.label = 'negative') AS neg,
                   COUNT(*) AS total
            FROM sentiment_results sr
            JOIN news n ON sr.news_id = n.news_id
            WHERE n.published_at BETWEEN %(start)s AND %(end)s
            """
            row = self.pg.fetchone(sql, {"start": start_t, "end": end_t})
            if not row or (row["total"] or 0) < 5:
                return None, 0
            t = row["total"]
            return (row["pos"] - row["neg"]) / t, t

        recent_score, recent_total = get_score(recent_start, now)
        prev_score, prev_total = get_score(prev_start, recent_start)

        if recent_score is None or prev_score is None:
            return []

        drop = prev_score - recent_score
        if drop >= self.sentiment_drop_threshold:
            return [{
                "alert_type": "sentiment_drop",
                "alert_level": "warning",
                "title": f"Market sentiment drop: {drop:+.2f}",
                "detail": (
                    f"Overall sentiment dropped by **{drop:.2f}** "
                    f"in the last {self.sentiment_drop_window} minutes.\n\n"
                    f"Previous window: score={prev_score:+.2f} ({prev_total} news)\n"
                    f"Current window: score={recent_score:+.2f} ({recent_total} news)"
                ),
                "related_sectors": [],
                "related_stocks": [],
            }]
        return []
