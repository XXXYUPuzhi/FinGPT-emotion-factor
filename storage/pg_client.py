"""
pg_client.py -- PostgreSQL client for persistent storage.

Handles all SQL operations: news records, entity extraction results,
FinBERT sentiment scores, ChatGLM deep analysis, sector time-series,
alerts, keyword stats, and strategy predictions.

Author: Puzhi YU
Date:   February 2026
"""

import os
from typing import Optional
from datetime import datetime, date

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values
from loguru import logger


class PGClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 5432,
                 user: str = "fingpt", password: str = "fingpt_password",
                 database: str = "fingpt_emotion"):
        self.conn_params = dict(
            host=host, port=port, user=user,
            password=password, database=database
        )
        self.conn = None
        self._connect()

    def _connect(self):
        try:
            self.conn = psycopg2.connect(**self.conn_params)
            self.conn.autocommit = True
            logger.info("PostgreSQL connection established")
        except Exception as e:
            logger.error(f"PostgreSQL connection failed: {e}")
            raise

    def _ensure_connection(self):
        if self.conn is None or self.conn.closed:
            self._connect()

    def execute(self, sql: str, params=None):
        self._ensure_connection()
        with self.conn.cursor() as cur:
            cur.execute(sql, params)

    def fetchone(self, sql: str, params=None) -> Optional[dict]:
        self._ensure_connection()
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchone()

    def fetchall(self, sql: str, params=None) -> list:
        self._ensure_connection()
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    # ==================== News ====================

    def insert_news(self, news: dict):
        """Insert a news record."""
        sql = """
        INSERT INTO news (news_id, source, title, content, clean_text, url,
                         priority, urgency_score, published_at)
        VALUES (%(news_id)s, %(source)s, %(title)s, %(content)s, %(clean_text)s,
                %(url)s, %(priority)s, %(urgency_score)s, %(published_at)s)
        ON CONFLICT (news_id) DO NOTHING
        """
        self.execute(sql, news)

    def get_news_by_id(self, news_id: str) -> Optional[dict]:
        return self.fetchone("SELECT * FROM news WHERE news_id = %s", (news_id,))

    # ==================== Entities ====================

    def insert_entities(self, news_id: str, entities: list):
        """Insert entity extraction results. entities: list of dict with entity_type, entity_value, stock_code."""
        if not entities:
            return
        sql = """
        INSERT INTO news_entities (news_id, entity_type, entity_value, stock_code)
        VALUES %s
        """
        values = [(news_id, e["entity_type"], e["entity_value"], e.get("stock_code"))
                  for e in entities]
        self._ensure_connection()
        with self.conn.cursor() as cur:
            execute_values(cur, sql, values)

    # ==================== Sentiment Results ====================

    def insert_sentiment(self, result: dict):
        """Insert FinBERT2 sentiment classification result."""
        sql = """
        INSERT INTO sentiment_results (news_id, label, score, model_version, inference_ms)
        VALUES (%(news_id)s, %(label)s, %(score)s, %(model_version)s, %(inference_ms)s)
        """
        self.execute(sql, result)

    def get_sentiment_stats(self, start_time: datetime, end_time: datetime,
                            sector: str = None) -> dict:
        """Get sentiment distribution in a time window."""
        params = {"start": start_time, "end": end_time}
        sector_filter = ""
        if sector:
            sector_filter = """
            AND sr.news_id IN (
                SELECT ne.news_id FROM news_entities ne
                WHERE ne.entity_type = 'sector' AND ne.entity_value = %(sector)s
            )
            """
            params["sector"] = sector

        sql = f"""
        SELECT sr.label, COUNT(*) as count
        FROM sentiment_results sr
        JOIN news n ON sr.news_id = n.news_id
        WHERE n.published_at BETWEEN %(start)s AND %(end)s
        {sector_filter}
        GROUP BY sr.label
        """
        rows = self.fetchall(sql, params)
        stats = {"positive": 0, "neutral": 0, "negative": 0, "total": 0}
        for row in rows:
            stats[row["label"]] = row["count"]
            stats["total"] += row["count"]
        return stats

    # ==================== Deep Analysis ====================

    def insert_deep_analysis(self, result: dict):
        """Insert ChatGLM2-6B deep analysis result."""
        sql = """
        INSERT INTO deep_analysis (news_id, fine_grained, intensity,
            affected_sectors, direction, time_horizon, key_phrases,
            model_version, inference_ms)
        VALUES (%(news_id)s, %(fine_grained)s, %(intensity)s,
            %(affected_sectors)s, %(direction)s, %(time_horizon)s, %(key_phrases)s,
            %(model_version)s, %(inference_ms)s)
        """
        self.execute(sql, result)

    # ==================== Sector Time Series ====================

    def upsert_sector_ts(self, sector_name: str, window_start: datetime,
                         window_minutes: int, positive: int, neutral: int,
                         negative: int, sentiment_score: float, total: int):
        sql = """
        INSERT INTO sector_sentiment_ts
            (sector_name, window_start, window_minutes,
             positive_count, neutral_count, negative_count,
             sentiment_score, total_news)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT DO NOTHING
        """
        self.execute(sql, (sector_name, window_start, window_minutes,
                          positive, neutral, negative, sentiment_score, total))

    # ==================== Alerts ====================

    def insert_alert(self, alert: dict) -> int:
        sql = """
        INSERT INTO alerts (alert_type, alert_level, title, detail,
                           related_sectors, related_stocks)
        VALUES (%(alert_type)s, %(alert_level)s, %(title)s, %(detail)s,
                %(related_sectors)s, %(related_stocks)s)
        RETURNING id
        """
        row = self.fetchone(sql, alert)
        return row["id"] if row else None

    def mark_alert_pushed(self, alert_id: int, channel: str):
        self.execute(
            "UPDATE alerts SET pushed = TRUE, push_channel = %s WHERE id = %s",
            (channel, alert_id)
        )

    # ==================== Keywords ====================

    def upsert_keyword_stats(self, keyword: str, sentiment_label: str,
                             stat_date: date, sector_name: str = None,
                             count: int = 1):
        sql = """
        INSERT INTO keyword_stats (keyword, sentiment_label, stat_date, sector_name, count)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT DO NOTHING
        """
        self.execute(sql, (keyword, sentiment_label, stat_date, sector_name, count))

    # ==================== Strategy Predictions ====================

    def insert_strategy_prediction(self, prediction: dict):
        """Insert a strategy prediction result."""
        sql = """
        INSERT INTO strategy_predictions
            (index_code, index_name, prediction_date, target_date,
             predicted_label, prob_down, prob_oscillation, prob_up,
             confidence, top_strategy)
        VALUES (%(index_code)s, %(index_name)s, %(prediction_date)s,
                %(target_date)s, %(predicted_label)s, %(prob_down)s,
                %(prob_oscillation)s, %(prob_up)s, %(confidence)s,
                %(top_strategy)s)
        ON CONFLICT (index_code, prediction_date)
        DO UPDATE SET predicted_label = EXCLUDED.predicted_label,
                      prob_down = EXCLUDED.prob_down,
                      prob_oscillation = EXCLUDED.prob_oscillation,
                      prob_up = EXCLUDED.prob_up,
                      confidence = EXCLUDED.confidence,
                      top_strategy = EXCLUDED.top_strategy
        """
        self.execute(sql, prediction)

    def get_latest_predictions(self) -> list:
        """Get the most recent predictions for all indices."""
        sql = """
        SELECT * FROM strategy_predictions
        WHERE prediction_date = (
            SELECT MAX(prediction_date) FROM strategy_predictions
        )
        ORDER BY index_code
        """
        return self.fetchall(sql)

    def update_prediction_actual(self, index_code: str, prediction_date: str,
                                 actual_label: str, actual_return: float):
        """Update a prediction with actual results."""
        sql = """
        UPDATE strategy_predictions
        SET actual_label = %s, actual_return = %s
        WHERE index_code = %s AND prediction_date = %s
        """
        self.execute(sql, (actual_label, actual_return,
                          index_code, prediction_date))

    # ==================== Utility ====================

    def init_tables(self, migration_path: str):
        """Run migration SQL file to create tables."""
        with open(migration_path, "r", encoding="utf-8") as f:
            sql = f.read()
        self._ensure_connection()
        old_autocommit = self.conn.autocommit
        self.conn.autocommit = True
        with self.conn.cursor() as cur:
            cur.execute(sql)
        self.conn.autocommit = old_autocommit
        logger.info("Database tables initialized")

    def close(self):
        if self.conn and not self.conn.closed:
            self.conn.close()
