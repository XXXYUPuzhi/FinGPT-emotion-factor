"""
indicators.py -- Six core sentiment analysis indicators.

1. Sentiment ratios (positive / neutral / negative distribution)
2. Negative keyword extraction and clustering
3. Sector sentiment ranking
4. Sentiment time-series with configurable windows
5. Anomaly detection (sudden sentiment shifts vs 24h baseline)
6. Multi-source event corroboration

Also includes periodic aggregation and daily report generation.

Author: Puzhi YU
Date:   February 2026
"""

from datetime import datetime, timedelta
from typing import Optional

from loguru import logger


class SentimentIndicators:
    """Computes investment-useful indicators from stored sentiment data."""

    def __init__(self, pg_client, redis_client=None):
        self.pg = pg_client
        self.redis = redis_client

    # ------------------------------------------------------------------ #
    # 1. Sentiment Ratios
    # ------------------------------------------------------------------ #

    def get_sentiment_ratios(self, hours: int = 24,
                             sector: Optional[str] = None) -> dict:
        """Get sentiment distribution in a time window.

        Returns:
            {
                "positive": int, "neutral": int, "negative": int,
                "total": int,
                "positive_pct": float, "neutral_pct": float, "negative_pct": float,
                "sentiment_index": float  # -1 (all negative) to +1 (all positive)
            }
        """
        end = datetime.now()
        start = end - timedelta(hours=hours)
        stats = self.pg.get_sentiment_stats(start, end, sector=sector)

        total = stats["total"] or 1
        result = {
            **stats,
            "positive_pct": round(stats["positive"] / total * 100, 1),
            "neutral_pct": round(stats["neutral"] / total * 100, 1),
            "negative_pct": round(stats["negative"] / total * 100, 1),
            "sentiment_index": round(
                (stats["positive"] - stats["negative"]) / total, 4
            ),
            "window_hours": hours,
            "sector": sector,
        }
        return result

    # ------------------------------------------------------------------ #
    # 2. Negative Keyword Extraction
    # ------------------------------------------------------------------ #

    def get_negative_keywords(self, hours: int = 24,
                              top_n: int = 20) -> list[dict]:
        """Extract top negative-context keywords.

        Returns list of {"keyword": str, "count": int, "sector": str|None}
        """
        end = datetime.now()
        start = end - timedelta(hours=hours)

        sql = """
        SELECT ks.keyword, SUM(ks.count) as total_count,
               ks.sector_name
        FROM keyword_stats ks
        WHERE ks.sentiment_label = 'negative'
          AND ks.stat_date >= %(start_date)s
        GROUP BY ks.keyword, ks.sector_name
        ORDER BY total_count DESC
        LIMIT %(limit)s
        """
        rows = self.pg.fetchall(sql, {
            "start_date": start.date(),
            "limit": top_n,
        })
        return [{"keyword": r["keyword"], "count": r["total_count"],
                 "sector": r["sector_name"]} for r in rows]

    # ------------------------------------------------------------------ #
    # 3. Sector Sentiment Ranking
    # ------------------------------------------------------------------ #

    def get_sector_ranking(self, hours: int = 24) -> list[dict]:
        """Rank sectors by sentiment score.

        Score = (positive - negative) / total, normalized to [-1, +1].
        Returns list sorted from most positive to most negative.
        """
        end = datetime.now()
        start = end - timedelta(hours=hours)

        sql = """
        SELECT ne.entity_value AS sector,
               COUNT(*) FILTER (WHERE sr.label = 'positive') AS positive,
               COUNT(*) FILTER (WHERE sr.label = 'neutral')  AS neutral,
               COUNT(*) FILTER (WHERE sr.label = 'negative') AS negative,
               COUNT(*) AS total
        FROM news_entities ne
        JOIN sentiment_results sr ON ne.news_id = sr.news_id
        JOIN news n ON ne.news_id = n.news_id
        WHERE ne.entity_type = 'sector'
          AND n.published_at BETWEEN %(start)s AND %(end)s
        GROUP BY ne.entity_value
        HAVING COUNT(*) >= 2
        ORDER BY (COUNT(*) FILTER (WHERE sr.label = 'positive')
                  - COUNT(*) FILTER (WHERE sr.label = 'negative'))::float
                  / COUNT(*) DESC
        """
        rows = self.pg.fetchall(sql, {"start": start, "end": end})
        results = []
        for r in rows:
            total = r["total"] or 1
            results.append({
                "sector": r["sector"],
                "positive": r["positive"],
                "neutral": r["neutral"],
                "negative": r["negative"],
                "total": r["total"],
                "score": round((r["positive"] - r["negative"]) / total, 4),
            })
        return results

    # ------------------------------------------------------------------ #
    # 4. Sentiment Time-Series
    # ------------------------------------------------------------------ #

    def get_sentiment_timeseries(self, hours: int = 24,
                                  interval_minutes: int = 30,
                                  sector: Optional[str] = None) -> list[dict]:
        """Get sentiment evolution over time windows.

        Returns list of {window_start, positive, neutral, negative, score}.
        """
        end = datetime.now()
        start = end - timedelta(hours=hours)

        sector_filter = ""
        params = {
            "start": start, "end": end,
            "interval": f"{interval_minutes} minutes",
        }
        if sector:
            sector_filter = """
            AND sr.news_id IN (
                SELECT news_id FROM news_entities
                WHERE entity_type = 'sector' AND entity_value = %(sector)s
            )
            """
            params["sector"] = sector

        sql = f"""
        WITH windows AS (
            SELECT generate_series(
                date_trunc('hour', %(start)s::timestamptz),
                %(end)s::timestamptz,
                %(interval)s::interval
            ) AS window_start
        )
        SELECT w.window_start,
               COUNT(*) FILTER (WHERE sr.label = 'positive') AS positive,
               COUNT(*) FILTER (WHERE sr.label = 'neutral')  AS neutral,
               COUNT(*) FILTER (WHERE sr.label = 'negative') AS negative,
               COUNT(sr.id) AS total
        FROM windows w
        LEFT JOIN sentiment_results sr
            ON sr.analyzed_at >= w.window_start
           AND sr.analyzed_at < w.window_start + %(interval)s::interval
           {sector_filter}
        LEFT JOIN news n ON sr.news_id = n.news_id
        GROUP BY w.window_start
        ORDER BY w.window_start
        """
        rows = self.pg.fetchall(sql, params)
        results = []
        for r in rows:
            total = r["total"] or 1
            results.append({
                "window_start": r["window_start"].isoformat() if r["window_start"] else None,
                "positive": r["positive"],
                "neutral": r["neutral"],
                "negative": r["negative"],
                "total": r["total"],
                "score": round((r["positive"] - r["negative"]) / total, 4)
                         if r["total"] > 0 else 0.0,
            })
        return results

    # ------------------------------------------------------------------ #
    # 5. Anomaly Detection
    # ------------------------------------------------------------------ #

    def detect_anomalies(self, window_minutes: int = 30,
                         sigma: float = 2.0) -> list[dict]:
        """Detect sectors where recent sentiment deviates significantly
        from historical average.

        Compares the latest window against the previous 24h average.
        Returns list of anomalies sorted by deviation magnitude.
        """
        now = datetime.now()
        window_start = now - timedelta(minutes=window_minutes)
        history_start = now - timedelta(hours=24)

        # Recent window per sector
        recent_sql = """
        SELECT ne.entity_value AS sector,
               COUNT(*) FILTER (WHERE sr.label = 'positive') AS pos,
               COUNT(*) FILTER (WHERE sr.label = 'negative') AS neg,
               COUNT(*) AS total
        FROM news_entities ne
        JOIN sentiment_results sr ON ne.news_id = sr.news_id
        JOIN news n ON ne.news_id = n.news_id
        WHERE ne.entity_type = 'sector'
          AND n.published_at >= %(window_start)s
        GROUP BY ne.entity_value
        HAVING COUNT(*) >= 2
        """
        recent = self.pg.fetchall(recent_sql, {"window_start": window_start})

        # Historical average per sector (last 24h excluding recent window)
        hist_sql = """
        SELECT ne.entity_value AS sector,
               COUNT(*) FILTER (WHERE sr.label = 'positive') AS pos,
               COUNT(*) FILTER (WHERE sr.label = 'negative') AS neg,
               COUNT(*) AS total
        FROM news_entities ne
        JOIN sentiment_results sr ON ne.news_id = sr.news_id
        JOIN news n ON ne.news_id = n.news_id
        WHERE ne.entity_type = 'sector'
          AND n.published_at BETWEEN %(hist_start)s AND %(window_start)s
        GROUP BY ne.entity_value
        """
        hist_rows = self.pg.fetchall(hist_sql, {
            "hist_start": history_start, "window_start": window_start,
        })
        hist_map = {}
        for r in hist_rows:
            t = r["total"] or 1
            hist_map[r["sector"]] = {
                "score": (r["pos"] - r["neg"]) / t,
                "total": r["total"],
            }

        anomalies = []
        for r in recent:
            sector = r["sector"]
            t = r["total"] or 1
            recent_score = (r["pos"] - r["neg"]) / t
            hist = hist_map.get(sector)
            if not hist or hist["total"] < 3:
                continue

            deviation = recent_score - hist["score"]
            # Simple threshold: if |deviation| > sigma * 0.3 (rough std proxy)
            if abs(deviation) > sigma * 0.3:
                anomalies.append({
                    "sector": sector,
                    "recent_score": round(recent_score, 4),
                    "historical_score": round(hist["score"], 4),
                    "deviation": round(deviation, 4),
                    "direction": "surge_positive" if deviation > 0 else "surge_negative",
                    "recent_total": r["total"],
                    "historical_total": hist["total"],
                })

        anomalies.sort(key=lambda x: abs(x["deviation"]), reverse=True)
        return anomalies

    # ------------------------------------------------------------------ #
    # 6. Multi-Source Event Corroboration
    # ------------------------------------------------------------------ #

    def get_multi_source_events(self, window_minutes: int = 30,
                                 min_sources: int = 3) -> list[dict]:
        """Find news topics covered by multiple independent sources.

        Uses keyword overlap within a time window to group related news.
        Events from 3+ sources are likely significant.
        """
        now = datetime.now()
        start = now - timedelta(minutes=window_minutes)

        # Get recent news with their keywords
        sql = """
        SELECT n.news_id, n.source, n.title, n.priority,
               sr.label AS sentiment,
               ARRAY_AGG(DISTINCT ne.entity_value) FILTER
                   (WHERE ne.entity_type IN ('company', 'sector', 'keyword'))
                   AS entities
        FROM news n
        LEFT JOIN sentiment_results sr ON n.news_id = sr.news_id
        LEFT JOIN news_entities ne ON n.news_id = ne.news_id
        WHERE n.published_at >= %(start)s
        GROUP BY n.news_id, n.source, n.title, n.priority, sr.label
        ORDER BY n.published_at DESC
        """
        rows = self.pg.fetchall(sql, {"start": start})

        if not rows:
            return []

        # Group by entity overlap (simple clustering)
        events = []
        used = set()
        for i, row in enumerate(rows):
            if row["news_id"] in used:
                continue
            entities_i = set(row["entities"] or [])
            if not entities_i:
                continue

            cluster = [row]
            sources = {row["source"]}
            used.add(row["news_id"])

            for j in range(i + 1, len(rows)):
                other = rows[j]
                if other["news_id"] in used:
                    continue
                entities_j = set(other["entities"] or [])
                if not entities_j:
                    continue
                # Check overlap ratio
                overlap = len(entities_i & entities_j)
                if overlap >= 1 and other["source"] not in sources:
                    cluster.append(other)
                    sources.add(other["source"])
                    used.add(other["news_id"])

            if len(sources) >= min_sources:
                sentiments = [c["sentiment"] for c in cluster if c["sentiment"]]
                events.append({
                    "topic": cluster[0]["title"],
                    "sources": list(sources),
                    "source_count": len(sources),
                    "news_count": len(cluster),
                    "shared_entities": list(entities_i),
                    "dominant_sentiment": max(
                        set(sentiments), key=sentiments.count
                    ) if sentiments else "neutral",
                    "priority": min(c["priority"] for c in cluster),
                })

        events.sort(key=lambda x: x["source_count"], reverse=True)
        return events

    # ------------------------------------------------------------------ #
    # Aggregate & Persist Time-Series
    # ------------------------------------------------------------------ #

    def aggregate_sector_timeseries(self, window_minutes: int = 30):
        """Compute and persist sector sentiment for the latest window.

        Called periodically by the scheduler.
        """
        now = datetime.now()
        window_start = now - timedelta(minutes=window_minutes)

        ranking = self.get_sector_ranking(hours=window_minutes / 60)
        persisted = 0

        for sector_data in ranking:
            try:
                self.pg.upsert_sector_ts(
                    sector_name=sector_data["sector"],
                    window_start=window_start,
                    window_minutes=window_minutes,
                    positive=sector_data["positive"],
                    neutral=sector_data["neutral"],
                    negative=sector_data["negative"],
                    sentiment_score=sector_data["score"],
                    total=sector_data["total"],
                )
                persisted += 1

                # Also update Redis real-time cache
                if self.redis:
                    self.redis.update_sector_sentiment(
                        sector_data["sector"],
                        score=sector_data["score"],
                        positive=sector_data["positive"],
                        neutral=sector_data["neutral"],
                        negative=sector_data["negative"],
                    )
            except Exception as e:
                logger.error(f"Failed to persist sector TS for "
                             f"{sector_data['sector']}: {e}")

        logger.info(f"Aggregated {persisted} sector time-series entries "
                    f"(window={window_minutes}min)")
        return persisted

    # ------------------------------------------------------------------ #
    # Report Generation
    # ------------------------------------------------------------------ #

    def generate_daily_report(self) -> str:
        """Generate daily sentiment summary in Markdown format."""
        ratios = self.get_sentiment_ratios(hours=24)
        ranking = self.get_sector_ranking(hours=24)
        neg_kw = self.get_negative_keywords(hours=24, top_n=10)
        anomalies = self.detect_anomalies(window_minutes=60)
        events = self.get_multi_source_events(window_minutes=60, min_sources=2)

        lines = [
            f"# FinGPT Emotion Daily Report",
            f"**Date**: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
            "## Overall Sentiment",
            f"- Total news analyzed: **{ratios['total']}**",
            f"- Positive: {ratios['positive']} ({ratios['positive_pct']}%)",
            f"- Neutral: {ratios['neutral']} ({ratios['neutral_pct']}%)",
            f"- Negative: {ratios['negative']} ({ratios['negative_pct']}%)",
            f"- Sentiment Index: **{ratios['sentiment_index']}** "
            f"({'bullish' if ratios['sentiment_index'] > 0.1 else 'bearish' if ratios['sentiment_index'] < -0.1 else 'neutral'})",
            "",
        ]

        if ranking:
            lines.append("## Sector Ranking (by sentiment)")
            top_positive = [s for s in ranking if s["score"] > 0][:5]
            top_negative = [s for s in ranking if s["score"] < 0][:5]

            if top_positive:
                lines.append("### Most Positive")
                for s in top_positive:
                    lines.append(
                        f"- {s['sector']}: score={s['score']:+.2f} "
                        f"(+{s['positive']}/-{s['negative']}, n={s['total']})"
                    )
            if top_negative:
                lines.append("### Most Negative")
                for s in top_negative:
                    lines.append(
                        f"- {s['sector']}: score={s['score']:+.2f} "
                        f"(+{s['positive']}/-{s['negative']}, n={s['total']})"
                    )
            lines.append("")

        if neg_kw:
            lines.append("## Top Negative Keywords")
            for kw in neg_kw:
                sector_str = f" [{kw['sector']}]" if kw["sector"] else ""
                lines.append(f"- {kw['keyword']} (x{kw['count']}){sector_str}")
            lines.append("")

        if anomalies:
            lines.append("## Anomalies Detected")
            for a in anomalies:
                arrow = "UP" if a["direction"] == "surge_positive" else "DOWN"
                lines.append(
                    f"- **{a['sector']}** {arrow}: "
                    f"{a['historical_score']:+.2f} -> {a['recent_score']:+.2f} "
                    f"(deviation={a['deviation']:+.2f})"
                )
            lines.append("")

        if events:
            lines.append("## Multi-Source Events")
            for e in events:
                lines.append(
                    f"- [{e['dominant_sentiment'].upper()}] {e['topic'][:60]}... "
                    f"({e['source_count']} sources: {', '.join(e['sources'])})"
                )
            lines.append("")

        return "\n".join(lines)
