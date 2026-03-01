"""
ner.py -- Named Entity Recognition tailored for Chinese financial text.

Extracts stock names/codes, regulatory bodies, industry sectors,
and keywords. Uses jieba segmentation with a custom financial
dictionary for speed (no GPU needed).

Author: Puzhi YU
Date:   February 2026
"""

import json
import os
import re
from typing import Optional

import jieba
from loguru import logger


# Stock code patterns
# A-share: 6xxxxx (SH), 0xxxxx/3xxxxx (SZ), 8xxxxx/4xxxxx (BJ)
STOCK_CODE_RE = re.compile(
    r"(?:(?:SH|SZ|BJ|sh|sz|bj)?\.?)?"
    r"([036][0-9]{5}|[48][0-9]{5})"
    r"(?:\.(?:SH|SZ|BJ|sh|sz|bj))?"
)

# Common stock name patterns (e.g., "贵州茅台(600519)")
STOCK_WITH_CODE_RE = re.compile(
    r"([\u4e00-\u9fa5A-Za-z]{2,8})\s*[（(]\s*(\d{6})\s*[）)]"
)


class FinancialNER:
    """Financial Named Entity Recognition."""

    def __init__(self, sectors_path: str = None):
        self.sectors_map = {}      # sector_name -> keywords list
        self.org_keywords = set()  # organization names
        self._load_config(sectors_path)
        self._init_jieba()

    def _load_config(self, sectors_path: str = None):
        if sectors_path and os.path.exists(sectors_path):
            with open(sectors_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            sw = data.get("shenwan_level1", {})
            for sector_name, info in sw.items():
                self.sectors_map[sector_name] = info.get("keywords", [])

        # Common financial organizations
        self.org_keywords = {
            "中国人民银行", "央行", "证监会", "银保监会", "银保监", "发改委",
            "财政部", "国资委", "商务部", "工信部", "科技部", "国务院",
            "交易所", "上交所", "深交所", "北交所", "港交所",
            "中金公司", "中信证券", "高盛", "摩根", "瑞银",
        }

    def _init_jieba(self):
        # Add financial terms to jieba
        for sector, keywords in self.sectors_map.items():
            jieba.add_word(sector, freq=1000, tag="sector")
            for kw in keywords:
                jieba.add_word(kw, freq=500, tag="fin")
        for org in self.org_keywords:
            jieba.add_word(org, freq=800, tag="org")

    def extract(self, text: str) -> dict:
        """Extract all entities from text.

        Returns:
            {
                "stocks": [{"name": "贵州茅台", "code": "600519.SH"}],
                "sectors": ["食品饮料", "银行"],
                "organizations": ["中国人民银行"],
                "persons": [],
                "keywords": ["降准", "货币政策"]
            }
        """
        result = {
            "stocks": [],
            "sectors": [],
            "organizations": [],
            "persons": [],
            "keywords": [],
        }

        if not text:
            return result

        # Extract stock codes
        result["stocks"] = self._extract_stocks(text)

        # Extract organizations
        result["organizations"] = self._extract_orgs(text)

        # Extract sectors
        result["sectors"] = self._extract_sectors(text)

        # Extract keywords via jieba
        result["keywords"] = self._extract_keywords(text)

        return result

    def _extract_stocks(self, text: str) -> list:
        stocks = []
        seen = set()

        # Pattern: 贵州茅台(600519)
        for match in STOCK_WITH_CODE_RE.finditer(text):
            name, code = match.group(1), match.group(2)
            suffix = self._code_to_suffix(code)
            full_code = f"{code}.{suffix}"
            if full_code not in seen:
                stocks.append({"name": name, "code": full_code})
                seen.add(full_code)

        # Standalone codes
        for match in STOCK_CODE_RE.finditer(text):
            code = match.group(1)
            suffix = self._code_to_suffix(code)
            full_code = f"{code}.{suffix}"
            if full_code not in seen:
                stocks.append({"name": "", "code": full_code})
                seen.add(full_code)

        return stocks

    def _code_to_suffix(self, code: str) -> str:
        if code.startswith("6"):
            return "SH"
        elif code.startswith("0") or code.startswith("3"):
            return "SZ"
        elif code.startswith("8") or code.startswith("4"):
            return "BJ"
        return "SH"

    def _extract_orgs(self, text: str) -> list:
        found = []
        for org in self.org_keywords:
            if org in text:
                found.append(org)
        return list(set(found))

    def _extract_sectors(self, text: str) -> list:
        found = []
        for sector_name, keywords in self.sectors_map.items():
            for kw in keywords:
                if kw in text:
                    found.append(sector_name)
                    break
        return list(set(found))

    def _extract_keywords(self, text: str, top_n: int = 10) -> list:
        """Extract keywords using jieba."""
        import jieba.analyse
        keywords = jieba.analyse.extract_tags(text, topK=top_n, withWeight=False)
        return keywords

    def to_entity_list(self, entities: dict, news_id: str = None) -> list:
        """Convert entity dict to flat list for database insertion."""
        result = []
        for stock in entities.get("stocks", []):
            result.append({
                "entity_type": "stock",
                "entity_value": stock.get("name", stock.get("code", "")),
                "stock_code": stock.get("code", ""),
            })
        for sector in entities.get("sectors", []):
            result.append({
                "entity_type": "sector",
                "entity_value": sector,
                "stock_code": None,
            })
        for org in entities.get("organizations", []):
            result.append({
                "entity_type": "org",
                "entity_value": org,
                "stock_code": None,
            })
        return result
