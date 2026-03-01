"""
classifier.py -- Keyword-based urgency scorer for financial news.

Assigns an urgency weight (1-10) by matching predefined keyword
categories (e.g. crash, policy, earnings). The weight maps to a
priority level: P0 (urgent), P1 (important), P2 (routine).

Author: Puzhi YU
Date:   February 2026
"""

import json
import os
from typing import Optional

from loguru import logger


class UrgencyScorer:
    """Score news urgency based on keyword matching."""

    def __init__(self, keywords_path: str = None):
        self.rules = {}
        self._load_keywords(keywords_path)

    def _load_keywords(self, keywords_path: str = None):
        if keywords_path and os.path.exists(keywords_path):
            with open(keywords_path, "r", encoding="utf-8") as f:
                self.rules = json.load(f)
        else:
            # Default rules
            self.rules = {
                "extreme_negative": {"weight": 10, "keywords": ["暴跌", "崩盘", "爆雷", "退市", "违约"]},
                "major_policy": {"weight": 8, "keywords": ["央行", "降息", "降准", "加息", "国务院"]},
                "general_negative": {"weight": 5, "keywords": ["下跌", "亏损", "减持", "处罚"]},
                "general_positive": {"weight": 3, "keywords": ["上涨", "盈利", "增持", "突破"]},
                "neutral": {"weight": 1, "keywords": []},
            }

    def score(self, text: str) -> int:
        """Score urgency of a news text. Returns the highest matching weight."""
        if not text:
            return 1

        max_weight = 1
        for category, rule in self.rules.items():
            weight = rule["weight"]
            for keyword in rule["keywords"]:
                if keyword in text:
                    max_weight = max(max_weight, weight)
                    if max_weight >= 10:
                        return max_weight  # Early return for highest
        return max_weight

    def get_priority(self, urgency_score: int) -> str:
        """Map urgency score to priority level."""
        if urgency_score >= 8:
            return "P0"
        elif urgency_score >= 3:
            return "P1"
        return "P2"

    def matched_keywords(self, text: str) -> list:
        """Return all matched keywords in the text."""
        matched = []
        for category, rule in self.rules.items():
            for keyword in rule["keywords"]:
                if keyword in text:
                    matched.append(keyword)
        return matched
