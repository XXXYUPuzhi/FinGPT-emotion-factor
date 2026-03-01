"""
finbert_sentiment.py -- Chinese FinBERT sentiment classifier.

Wraps yiyanghkust/finbert-tone-chinese for 3-class classification
(positive / negative / neutral). The underlying model is
bert-base-chinese fine-tuned on ~8k analyst-report sentences.
Reported accuracy ~0.88, macro-F1 ~0.87.

Supports single-text and batched inference on CPU or GPU.

Author: Puzhi YU
Date:   February 2026
"""

import os
import time
from typing import Optional

import torch
from loguru import logger
from transformers import (
    AutoModelForSequenceClassification,
    BertTokenizerFast,
    TextClassificationPipeline,
)

# Ensure HuggingFace mirror is set for China servers
if os.getenv("HF_ENDPOINT"):
    os.environ["HF_ENDPOINT"] = os.getenv("HF_ENDPOINT")

# Label mapping for finbert-tone-chinese (supports both formats)
LABEL_MAP = {
    "LABEL_0": "neutral",
    "LABEL_1": "positive",
    "LABEL_2": "negative",
    "Neutral": "neutral",
    "Positive": "positive",
    "Negative": "negative",
    "neutral": "neutral",
    "positive": "positive",
    "negative": "negative",
}


class FinBERTSentiment:
    """Chinese financial sentiment analyzer using FinBERT.

    Classifies text into positive / negative / neutral
    with confidence scores.
    """

    MODEL_NAME = "yiyanghkust/finbert-tone-chinese"

    def __init__(self, model_path: Optional[str] = None, device: str = "auto"):
        """
        Args:
            model_path: Local path or HuggingFace model ID.
                        Defaults to yiyanghkust/finbert-tone-chinese.
            device: "auto", "cpu", or "cuda".
        """
        self.model_path = model_path or self.MODEL_NAME
        self._pipeline = None
        self._device = device
        self._loaded = False

    def load(self):
        """Load model and tokenizer."""
        if self._loaded:
            return

        logger.info(f"Loading FinBERT sentiment model: {self.model_path}")
        start = time.time()

        # Determine device
        if self._device == "auto":
            device_id = 0 if torch.cuda.is_available() else -1
        elif self._device == "cuda":
            device_id = 0
        else:
            device_id = -1

        model = AutoModelForSequenceClassification.from_pretrained(
            self.model_path
        )
        tokenizer = BertTokenizerFast.from_pretrained(self.model_path)

        self._pipeline = TextClassificationPipeline(
            model=model,
            tokenizer=tokenizer,
            device=device_id,
            top_k=None,
            truncation=True,
            max_length=512,
        )

        elapsed = time.time() - start
        device_name = "GPU" if device_id >= 0 else "CPU"
        logger.info(f"FinBERT loaded on {device_name} in {elapsed:.1f}s")
        self._loaded = True

    def predict(self, text: str) -> dict:
        """Predict sentiment for a single text.

        Args:
            text: Chinese financial text to analyze.

        Returns:
            {
                "label": "positive" | "negative" | "neutral",
                "confidence": float (0-1),
                "scores": {"positive": float, "negative": float, "neutral": float}
            }
        """
        if not self._loaded:
            self.load()

        if not text or not text.strip():
            return {
                "label": "neutral",
                "confidence": 1.0,
                "scores": {"positive": 0.0, "negative": 0.0, "neutral": 1.0},
            }

        # Truncate very long text
        text = text[:1000]

        result = self._pipeline(text)
        # result is [[{'label': 'LABEL_0', 'score': ...}, ...]]
        scores_raw = result[0]

        scores = {}
        for item in scores_raw:
            sentiment = LABEL_MAP.get(item["label"], "neutral")
            scores[sentiment] = round(item["score"], 4)

        # Find the highest scoring label
        best_label = max(scores, key=scores.get)
        confidence = scores[best_label]

        return {
            "label": best_label,
            "confidence": round(confidence, 4),
            "scores": scores,
        }

    def predict_batch(self, texts: list[str], batch_size: int = 32) -> list[dict]:
        """Predict sentiment for a batch of texts.

        Args:
            texts: List of Chinese financial texts.
            batch_size: Inference batch size.

        Returns:
            List of prediction dicts (same format as predict).
        """
        if not self._loaded:
            self.load()

        if not texts:
            return []

        # Filter and truncate
        processed = [t[:1000] if t and t.strip() else "" for t in texts]

        results = []
        for i in range(0, len(processed), batch_size):
            batch = processed[i:i + batch_size]

            # Handle empty strings
            batch_results = []
            non_empty_indices = []
            non_empty_texts = []

            for j, text in enumerate(batch):
                if text.strip():
                    non_empty_indices.append(j)
                    non_empty_texts.append(text)
                else:
                    batch_results.append((j, {
                        "label": "neutral",
                        "confidence": 1.0,
                        "scores": {"positive": 0.0, "negative": 0.0, "neutral": 1.0},
                    }))

            if non_empty_texts:
                pipe_results = self._pipeline(non_empty_texts)
                for idx, scores_raw in zip(non_empty_indices, pipe_results):
                    scores = {}
                    for item in scores_raw:
                        sentiment = LABEL_MAP.get(item["label"], "neutral")
                        scores[sentiment] = round(item["score"], 4)
                    best_label = max(scores, key=scores.get)
                    batch_results.append((idx, {
                        "label": best_label,
                        "confidence": round(scores[best_label], 4),
                        "scores": scores,
                    }))

            # Sort by original index
            batch_results.sort(key=lambda x: x[0])
            results.extend([r[1] for r in batch_results])

        return results

    def is_loaded(self) -> bool:
        return self._loaded
