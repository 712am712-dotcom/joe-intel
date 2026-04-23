"""
signals/scorer.py — joe-intel pre-filter and keyword scoring.

Runs BEFORE any LLM call to discard noise cheaply.
Adapted from ae-intel's spike detector — same architecture, different entity
and action sets tuned for consumer personal finance signals.

Hard rule: reject anything matching _TRADER_NOISE patterns. These signals
belong to Kal (@kalmakestrades), not Joe (@investwithjoe).
"""
from __future__ import annotations

import re
import time

# ── Consumer finance entities (always worth evaluating) ───────────────────────
_PRIMARY_INSTITUTIONS: frozenset[str] = frozenset({
    "federal reserve",
    "fed",
    "fomc",
    "bureau of labor statistics",
    "bls",
    "treasury",
    "irs",
    "social security",
    "medicare",
    "medicaid",
    "congress",
    "senate",
    "white house",
})

_CONSUMER_ENTITIES: frozenset[str] = frozenset({
    "s&p 500",
    "s&p500",
    "sp500",
    "dow jones",
    "dow",
    "nasdaq",
    "cpi",
    "inflation",
    "interest rate",
    "interest rates",
    "mortgage",
    "mortgage rate",
    "401k",
    "401(k)",
    "ira",
    "roth",
    "roth ira",
    "traditional ira",
    "hsa",
    "social security",
    "medicare",
    "fidelity",
    "vanguard",
    "schwab",
    "robinhood",
    "paycheck",
    "wages",
    "wage",
    "salary",
    "unemployment",
    "jobs report",
    "job openings",
    "gas prices",
    "energy prices",
    "credit card",
    "auto loan",
    "student loan",
    "tax",
    "taxes",
    "tax cut",
    "tax hike",
    "tariff",
    "tariffs",
    "recession",
    "gdp",
    "bank",
    "banks",
    "savings",
    "savings account",
    "hysa",
    "cd rate",
    "certificate of deposit",
    "layoffs",
    "hiring",
    "consumer price",
    "housing market",
    "home prices",
    "rent",
})

_ALL_ENTITIES: frozenset[str] = _PRIMARY_INSTITUTIONS | _CONSUMER_ENTITIES

# ── Action words (required alongside entity for generic sources) ───────────────
_ACTION_WORDS: frozenset[str] = frozenset({
    "raises",
    "raised",
    "cuts",
    "cut",
    "hikes",
    "hiked",
    "holds",
    "held",
    "pauses",
    "paused",
    "announces",
    "announced",
    "reports",
    "reported",
    "surges",
    "surged",
    "drops",
    "dropped",
    "falls",
    "fell",
    "hits",
    "rises",
    "rose",
    "declines",
    "declined",
    "extends",
    "expires",
    "changes",
    "changed",
    "new",
    "record",
    "limits",
    "caps",
    "increases",
    "decreases",
    "expands",
    "shrinks",
    "added",
    "lost",
    "spike",
    "spiked",
    "crash",
    "crashed",
})

_NUMBER_PATTERN = re.compile(
    r'\$[\d,.]+[BMKbmk]?|\d+[\d,.]*\s*(?:billion|million|%|percent|basis points?|bps)',
    re.IGNORECASE,
)

# ── Official data source names (bypass action-word requirement) ───────────────
OFFICIAL_SOURCES: frozenset[str] = frozenset({
    "Federal Reserve",
    "BLS",
    "Treasury",
    "IRS",
})

# ── Hard trader-noise reject patterns (Kal's domain — never Joe's) ────────────
_TRADER_NOISE: list[str] = [
    "implied volatility",
    "options flow",
    "put/call",
    "put call ratio",
    "dark pool",
    "technical analysis",
    "support level",
    "resistance level",
    "moving average",
    "rsi",
    "macd",
    "fibonacci",
    "short squeeze",
    "gamma squeeze",
    "m&a arbitrage",
    "merger arbitrage",
    "kalshi",
    "prediction market",
    "futures contract",
    "options contract",
    "derivatives",
    "hedge fund strategy",
    "algo trading",
    "high frequency",
    "earnings play",
    "straddle",
    "strangle",
    "spread trade",
]

# ── Generic noise (discard without processing) ─────────────────────────────────
_NOISE_PATTERNS: list[str] = [
    "top 10",
    "top 5",
    "here are the",
    "best ways to",
    "roundup",
    "week in review",
    "monthly digest",
    "weekly digest",
    "listicle",
    "tips for saving",
    "10 things",
    "you need to know",
    "everything you need",
]

_GENERIC_TOPICS: list[str] = [
    "the future of the economy",
    "why the market",
    "investing for beginners",
    "introduction to",
    "history of the stock",
    "how to get rich",
    "wealth mindset",
    "millionaire habits",
]

# ── 24h cluster state ─────────────────────────────────────────────────────────
_topic_cluster: dict[str, dict] = {}
_CLUSTER_WINDOW_SECONDS = 24 * 60 * 60
_CLUSTER_THRESHOLD = 3


def _extract_topic_key(title: str) -> str:
    stop = {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "shall", "can", "to", "of", "in", "for",
        "on", "with", "at", "by", "from", "up", "about", "into", "through",
        "it", "its", "this", "that", "they", "their", "what", "which",
        "who", "and", "or", "but", "if", "as", "new", "just",
    }
    words = re.sub(r'[^\w\s]', '', title.lower()).split()
    significant = [w for w in words if w not in stop and len(w) > 2]
    return " ".join(significant[:4])


def _update_cluster(topic_key: str) -> int:
    now = time.time()
    expired = [k for k, v in _topic_cluster.items()
               if now - v["first_seen"] > _CLUSTER_WINDOW_SECONDS]
    for k in expired:
        del _topic_cluster[k]

    key_words = set(topic_key.split())
    matched_key = None
    for existing_key in list(_topic_cluster.keys()):
        existing_words = set(existing_key.split())
        if len(key_words & existing_words) >= 2:
            matched_key = existing_key
            break

    if matched_key:
        _topic_cluster[matched_key]["count"] += 1
        count = _topic_cluster[matched_key]["count"]
    else:
        _topic_cluster[topic_key] = {"first_seen": now, "count": 1}
        count = 1

    if count >= 5:
        return 2
    elif count >= _CLUSTER_THRESHOLD:
        return 1
    return 0


def _time_decay_score(pub_date_str: str) -> int:
    if not pub_date_str:
        return 0
    try:
        import email.utils
        parsed = email.utils.parsedate_to_datetime(pub_date_str)
        age_hours = (time.time() - parsed.timestamp()) / 3600
        if age_hours <= 12:
            return 0
        elif age_hours <= 48:
            return -1
        else:
            return -2
    except Exception:
        return 0


def _has_entity(text: str) -> tuple[bool, bool]:
    lower = text.lower()
    for entity in _PRIMARY_INSTITUTIONS:
        if entity in lower:
            return True, True
    for entity in _CONSUMER_ENTITIES:
        if entity in lower:
            return True, False
    return False, False


def _has_action(text: str) -> bool:
    lower = text.lower()
    return any(action in lower for action in _ACTION_WORDS)


def _is_trader_noise(text: str) -> bool:
    lower = text.lower()
    return any(pattern in lower for pattern in _TRADER_NOISE)


def _is_noise(text: str) -> bool:
    lower = text.lower()
    if any(p in lower for p in _NOISE_PATTERNS):
        return True
    if any(t in lower for t in _GENERIC_TOPICS):
        return True
    return False


def keyword_priority(title: str, description: str = "", source_name: str = "") -> str:
    """
    Returns: "high" | "context" | "skip"
    """
    text = (title + " " + description)

    # Hard reject: trader noise (Kal's domain)
    if _is_trader_noise(text):
        return "skip"

    if _is_noise(text):
        return "skip"

    has_entity, is_primary = _has_entity(text)
    if not has_entity:
        return "skip"

    has_action = _has_action(text)
    has_number = bool(_NUMBER_PATTERN.search(title))

    # Official government/Fed sources: entity alone is enough
    if source_name in OFFICIAL_SOURCES and has_entity:
        return "high"

    # Entity + action or number → high
    if has_entity and (has_action or has_number):
        return "high"

    return "context"


def score_article(
    title: str,
    description: str = "",
    source_name: str = "",
    is_primary_source: bool = False,
    pub_date: str = "",
) -> int:
    """Pre-LLM score 0–10."""
    _, is_primary_institution = _has_entity(title + " " + description)
    base = 6 if is_primary_institution else 5

    if source_name in OFFICIAL_SOURCES:
        base = min(10, base + 2)

    if _has_action(title + " " + description):
        base = min(10, base + 1)

    if _NUMBER_PATTERN.search(title):
        base = min(10, base + 1)

    if is_primary_source:
        base = min(10, base + 1)

    topic_key = _extract_topic_key(title)
    cluster_boost = _update_cluster(topic_key)
    base = min(10, base + cluster_boost)

    decay = _time_decay_score(pub_date)
    base = max(0, base + decay)

    return base
