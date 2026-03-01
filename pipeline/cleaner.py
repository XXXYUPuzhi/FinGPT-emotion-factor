"""
cleaner.py -- Text cleaning utilities for financial news.

Strips HTML tags, removes boilerplate disclaimers common in Chinese
financial articles, normalizes whitespace, and converts full-width
characters to half-width.

Author: Puzhi YU
Date:   February 2026
"""

import re
import html


# Common boilerplate patterns to remove
BOILERPLATE_PATTERNS = [
    r"以上内容仅供参考.*",
    r"投资有风险.*",
    r"本文不构成.*",
    r"免责声明.*",
    r"责任编辑[：:]\s*\S+",
    r"\(编辑[：:]\s*\S+\)",
    r"【.*?声明.*?】",
    r"来源[：:]\s*\S+",
    r"记者[：:]\s*\S+",
    r"原标题[：:]\s*",
    r"转自[：:]\s*\S+",
    r"炒股开户.*",
    r"点击进入.*",
    r"扫码下载.*",
]

# Compile patterns
_BOILERPLATE_RE = [re.compile(p) for p in BOILERPLATE_PATTERNS]

# HTML tag pattern
_HTML_TAG_RE = re.compile(r"<[^>]+>")
# Multiple whitespace
_MULTI_SPACE_RE = re.compile(r"\s+")
# Full-width to half-width mapping for common chars
_FULLWIDTH_MAP = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
)


def clean_text(text: str) -> str:
    """Full cleaning pipeline for a piece of financial news text.

    Steps:
    1. HTML unescape and strip tags
    2. Remove boilerplate / disclaimers
    3. Normalize whitespace
    4. Full-width to half-width conversion
    5. Strip leading/trailing whitespace
    """
    if not text:
        return ""

    # 1. HTML
    text = html.unescape(text)
    text = _HTML_TAG_RE.sub("", text)

    # 2. Boilerplate removal
    for pattern in _BOILERPLATE_RE:
        text = pattern.sub("", text)

    # 3. Normalize whitespace
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _MULTI_SPACE_RE.sub(" ", text)

    # 4. Full-width to half-width
    text = text.translate(_FULLWIDTH_MAP)

    # 5. Strip
    text = text.strip()

    return text


def clean_title(title: str) -> str:
    """Clean a news title (lighter cleaning than content)."""
    if not title:
        return ""
    title = html.unescape(title)
    title = _HTML_TAG_RE.sub("", title)
    title = title.translate(_FULLWIDTH_MAP)
    title = _MULTI_SPACE_RE.sub(" ", title)
    return title.strip()
