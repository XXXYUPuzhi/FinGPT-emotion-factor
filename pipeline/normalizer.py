"""
normalizer.py -- Orchestrates the full news processing pipeline.

Takes raw NewsItem objects through cleaning, NER, urgency scoring,
FinBERT sentiment classification, database persistence, and Redis
streaming. P0 items are additionally queued for deep analysis via
ChatGLM2-6B + FinGPT LoRA.

Author: Puzhi YU
Date:   February 2026
"""

import os
import time
from datetime import datetime, date

from loguru import logger

from pipeline.cleaner import clean_text, clean_title
from pipeline.ner import FinancialNER
from pipeline.classifier import UrgencyScorer
from pipeline.dedup import DedupFilter


class NewsPipeline:
    """Complete news processing pipeline.

    Raw news → Clean → NER → Classify → Score →
    Sentiment (FinBERT) → Normalize → Publish
    Deep Analysis (ChatGLM2, P0 only) runs asynchronously.
    """

    def __init__(self, redis_client=None, pg_client=None,
                 config_dir: str = "config",
                 enable_sentiment: bool = True,
                 enable_deep: bool = True):
        self.redis = redis_client
        self.pg = pg_client

        sectors_path = os.path.join(config_dir, "sectors.json")
        keywords_path = os.path.join(config_dir, "keywords.json")

        self.ner = FinancialNER(sectors_path=sectors_path)
        self.scorer = UrgencyScorer(keywords_path=keywords_path)
        self.dedup = DedupFilter(redis_client) if redis_client else None

        # Sentiment models (lazy-loaded)
        self._finbert = None
        self._deep_analyzer = None
        self._enable_sentiment = enable_sentiment
        self._enable_deep = enable_deep

        # P0 deep analysis queue (processed asynchronously)
        self._deep_queue = []

        logger.info("NewsPipeline initialized"
                     f" (sentiment={enable_sentiment}, deep={enable_deep})")

    def _get_finbert(self):
        """Lazy-load FinBERT sentiment model."""
        if self._finbert is None and self._enable_sentiment:
            try:
                from models.finbert_sentiment import FinBERTSentiment
                self._finbert = FinBERTSentiment()
                self._finbert.load()
            except Exception as e:
                logger.error(f"Failed to load FinBERT: {e}")
                self._enable_sentiment = False
        return self._finbert

    def _get_deep_analyzer(self):
        """Lazy-load ChatGLM2 + FinGPT deep analyzer."""
        if self._deep_analyzer is None and self._enable_deep:
            try:
                from models.deep_analyzer import DeepAnalyzer
                self._deep_analyzer = DeepAnalyzer()
                self._deep_analyzer.load()
            except Exception as e:
                logger.error(f"Failed to load DeepAnalyzer: {e}")
                self._enable_deep = False
        return self._deep_analyzer

    def process(self, news_item) -> dict:
        """Process a single NewsItem through the full pipeline.

        Args:
            news_item: A NewsItem object from a collector

        Returns:
            Standardized dict ready for storage and analysis, or None if filtered
        """
        raw = news_item.to_dict()

        # Note: dedup is already handled by collector.collect()
        # No need to re-check here

        # 1. Text cleaning
        clean_t = clean_title(raw["title"])
        clean_c = clean_text(raw.get("content", ""))
        analysis_text = f"{clean_t} {clean_c}".strip()

        # 3. Entity extraction
        entities = self.ner.extract(analysis_text)

        # 4. Urgency scoring
        urgency_score = self.scorer.score(analysis_text)
        priority = self.scorer.get_priority(urgency_score)
        matched_keywords = self.scorer.matched_keywords(analysis_text)

        # 5. FinBERT Sentiment Classification
        sentiment = {"label": "neutral", "confidence": 0.0, "scores": {}}
        inference_ms = 0
        finbert = self._get_finbert()
        if finbert:
            try:
                t0 = time.time()
                sentiment = finbert.predict(analysis_text)
                inference_ms = int((time.time() - t0) * 1000)
            except Exception as e:
                logger.error(f"FinBERT predict error: {e}")

        # 6. Build standardized output
        output = {
            "news_id": raw["news_id"],
            "source": raw["source"],
            "title": clean_t,
            "content": raw.get("content", ""),
            "clean_text": analysis_text,
            "url": raw.get("url", ""),
            "priority": priority,
            "urgency_score": urgency_score,
            "sentiment": sentiment["label"],
            "sentiment_confidence": sentiment["confidence"],
            "sentiment_scores": sentiment.get("scores", {}),
            "published_at": raw["published_at"],
            "collected_at": raw.get("collected_at", datetime.now().isoformat()),
            "entities": entities,
            "keywords": matched_keywords + entities.get("keywords", []),
        }

        # 7. Persist to database
        if self.pg:
            try:
                self.pg.insert_news({
                    "news_id": output["news_id"],
                    "source": output["source"],
                    "title": output["title"],
                    "content": output["content"],
                    "clean_text": output["clean_text"],
                    "url": output["url"],
                    "priority": output["priority"],
                    "urgency_score": output["urgency_score"],
                    "published_at": output["published_at"],
                })
                # Insert entities
                entity_list = self.ner.to_entity_list(entities)
                if entity_list:
                    self.pg.insert_entities(output["news_id"], entity_list)

                # Insert sentiment result
                if finbert:
                    self.pg.insert_sentiment({
                        "news_id": output["news_id"],
                        "label": sentiment["label"],
                        "score": sentiment["confidence"],
                        "model_version": "finbert-tone-chinese-v1",
                        "inference_ms": inference_ms,
                    })

                # Update keyword stats
                today = date.today()
                for kw in matched_keywords[:10]:
                    try:
                        self.pg.upsert_keyword_stats(
                            kw, sentiment["label"], today,
                            sector_name=(entities.get("sectors", [None])[0]
                                         if entities.get("sectors") else None),
                        )
                    except Exception:
                        pass

            except Exception as e:
                logger.error(f"DB insert error: {e}")

        # 8. Publish to Redis stream
        if self.redis:
            try:
                stream_data = {
                    "news_id": output["news_id"],
                    "source": output["source"],
                    "title": output["title"],
                    "clean_text": output["clean_text"],
                    "priority": output["priority"],
                    "urgency_score": str(output["urgency_score"]),
                    "sentiment": output["sentiment"],
                    "sentiment_confidence": str(output["sentiment_confidence"]),
                    "published_at": output["published_at"],
                }
                self.redis.publish_news("news_stream", stream_data)
                self.redis.incr_source_count(output["source"])

                # Track sentiment by sector in Redis
                for sector in entities.get("sectors", []):
                    self.redis.incr_sector_sentiment(
                        sector, sentiment["label"]
                    )
            except Exception as e:
                logger.error(f"Redis publish error: {e}")

        # 9. Queue P0 items for deep analysis
        if priority == "P0" and self._enable_deep:
            self._deep_queue.append(output)

        return output

    def process_batch(self, news_items: list) -> list:
        """Process multiple news items."""
        results = []
        for item in news_items:
            result = self.process(item)
            if result:
                results.append(result)

        # Process deep analysis queue (P0 items)
        self._process_deep_queue()

        return results

    def _process_deep_queue(self):
        """Run deep analysis on queued P0 items."""
        if not self._deep_queue:
            return

        analyzer = self._get_deep_analyzer()
        if not analyzer:
            self._deep_queue.clear()
            return

        items = self._deep_queue[:]
        self._deep_queue.clear()

        for item in items:
            try:
                t0 = time.time()
                deep_result = analyzer.deep_analyze(item["clean_text"])
                inference_ms = int((time.time() - t0) * 1000)

                logger.info(
                    f"[DeepAnalysis] {item['title'][:50]}... → "
                    f"{deep_result['sentiment']} ({inference_ms}ms)"
                )

                # Persist deep analysis
                if self.pg:
                    self.pg.insert_deep_analysis({
                        "news_id": item["news_id"],
                        "fine_grained": deep_result["sentiment"],
                        "intensity": 0.8 if deep_result["sentiment"] != "neutral" else 0.3,
                        "affected_sectors": deep_result.get("sectors", []),
                        "direction": deep_result["sentiment"],
                        "time_horizon": "short",
                        "key_phrases": [deep_result.get("suggestion", "")] if deep_result.get("suggestion") else [],
                        "model_version": "fingpt-v31-chatglm2-6b",
                        "inference_ms": inference_ms,
                    })

            except Exception as e:
                logger.error(f"Deep analysis error: {e}")
