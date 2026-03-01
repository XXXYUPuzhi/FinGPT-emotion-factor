"""
deep_analyzer.py -- ChatGLM2-6B + FinGPT LoRA deep analysis module.

Reserved for P0 (high-urgency) news only. Generates a structured
analysis including sentiment label, affected sectors, market impact
reasoning, and investment suggestions.

Base model:  THUDM/chatglm2-6b
LoRA adapter: oliverwang15/FinGPT_v31_ChatGLM2_Sentiment_Instruction_LoRA_FT
GPU memory:  ~13 GB with 8-bit quantization

Author: Puzhi YU
Date:   February 2026
"""

import time
from typing import Optional

import torch
from loguru import logger


class DeepAnalyzer:
    """Deep financial news analyzer using ChatGLM2-6B + FinGPT LoRA.

    Only used for P0 / high-urgency news items.
    Generates sentiment label + reasoning + investment suggestion.
    """

    BASE_MODEL = "THUDM/chatglm2-6b"
    LORA_MODEL = "oliverwang15/FinGPT_v31_ChatGLM2_Sentiment_Instruction_LoRA_FT"

    # Prompt templates
    SENTIMENT_PROMPT = (
        "Instruction: What is the sentiment of this news? "
        "Please choose an answer from {negative/neutral/positive}\n"
        "Input: {text}\n"
        "Answer: "
    )

    ANALYSIS_PROMPT = (
        "Instruction: 请对以下金融新闻进行深度分析，包括：\n"
        "1. 情感判断（正面/负面/中性）\n"
        "2. 影响的行业板块\n"
        "3. 可能对市场的影响\n"
        "4. 投资建议\n"
        "请用中文回答。\n"
        "Input: {text}\n"
        "Answer: "
    )

    def __init__(
        self,
        base_model_path: Optional[str] = None,
        lora_model_path: Optional[str] = None,
        load_in_8bit: bool = True,
    ):
        self.base_model_path = base_model_path or self.BASE_MODEL
        self.lora_model_path = lora_model_path or self.LORA_MODEL
        self.load_in_8bit = load_in_8bit
        self._model = None
        self._tokenizer = None
        self._loaded = False

    def load(self):
        """Load base model + LoRA adapter."""
        if self._loaded:
            return

        logger.info(f"Loading ChatGLM2-6B from: {self.base_model_path}")
        logger.info(f"Loading FinGPT LoRA from: {self.lora_model_path}")
        start = time.time()

        from transformers import AutoModel, AutoTokenizer
        from peft import PeftModel

        self._tokenizer = AutoTokenizer.from_pretrained(
            self.base_model_path, trust_remote_code=True
        )

        # Load base model with 8-bit quantization
        if self.load_in_8bit and torch.cuda.is_available():
            base_model = AutoModel.from_pretrained(
                self.base_model_path,
                trust_remote_code=True,
                load_in_8bit=True,
                device_map="auto",
            )
        else:
            base_model = AutoModel.from_pretrained(
                self.base_model_path,
                trust_remote_code=True,
            )
            if torch.cuda.is_available():
                base_model = base_model.half().cuda()

        # Apply LoRA adapter
        self._model = PeftModel.from_pretrained(base_model, self.lora_model_path)
        self._model = self._model.eval()

        elapsed = time.time() - start
        logger.info(f"DeepAnalyzer loaded in {elapsed:.1f}s "
                     f"(8bit={self.load_in_8bit})")
        self._loaded = True

    def predict_sentiment(self, text: str) -> dict:
        """Quick sentiment classification using FinGPT prompt.

        Returns:
            {"label": "positive"|"negative"|"neutral", "raw_output": str}
        """
        if not self._loaded:
            self.load()

        prompt = self.SENTIMENT_PROMPT.format(text=text[:800])
        output = self._generate(prompt, max_new_tokens=10)

        # Parse output
        label = "neutral"
        output_lower = output.strip().lower()
        if "positive" in output_lower or "正面" in output_lower:
            label = "positive"
        elif "negative" in output_lower or "负面" in output_lower:
            label = "negative"

        return {"label": label, "raw_output": output.strip()}

    def deep_analyze(self, text: str) -> dict:
        """Full deep analysis for P0 news.

        Returns:
            {
                "sentiment": str,
                "analysis": str,
                "sectors": list[str],
                "suggestion": str,
                "raw_output": str,
            }
        """
        if not self._loaded:
            self.load()

        prompt = self.ANALYSIS_PROMPT.format(text=text[:1500])
        output = self._generate(prompt, max_new_tokens=500)

        # Parse structured output
        result = {
            "sentiment": "neutral",
            "analysis": output.strip(),
            "sectors": [],
            "suggestion": "",
            "raw_output": output.strip(),
        }

        # Try to extract sentiment from output
        if any(w in output for w in ["正面", "积极", "利好", "positive"]):
            result["sentiment"] = "positive"
        elif any(w in output for w in ["负面", "消极", "利空", "negative"]):
            result["sentiment"] = "negative"

        # Extract sector mentions
        sector_keywords = [
            "银行", "保险", "证券", "房地产", "医药", "科技", "新能源",
            "消费", "制造", "汽车", "半导体", "军工", "农业", "食品",
            "有色", "钢铁", "化工", "电力", "通信", "传媒", "计算机",
        ]
        result["sectors"] = [s for s in sector_keywords if s in output]

        # Extract investment suggestion (look for key phrases)
        suggestion_markers = ["投资建议", "建议", "操作建议"]
        for marker in suggestion_markers:
            if marker in output:
                idx = output.index(marker)
                suggestion_text = output[idx:]
                # Take until next section or end
                for end_marker in ["\n\n", "。\n"]:
                    if end_marker in suggestion_text:
                        suggestion_text = suggestion_text[:suggestion_text.index(end_marker) + 1]
                        break
                result["suggestion"] = suggestion_text.strip()
                break

        return result

    def _generate(self, prompt: str, max_new_tokens: int = 256) -> str:
        """Generate text from prompt."""
        inputs = self._tokenizer(prompt, return_tensors="pt")
        if torch.cuda.is_available():
            inputs = {k: v.cuda() for k, v in inputs.items()}

        with torch.no_grad():
            outputs = self._model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                temperature=0.1,
                num_beams=1,
            )

        # Decode only the generated part
        input_len = inputs["input_ids"].shape[1]
        generated = outputs[0][input_len:]
        return self._tokenizer.decode(generated, skip_special_tokens=True)

    def is_loaded(self) -> bool:
        return self._loaded
