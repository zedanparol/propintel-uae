"""Understanding the question (offline, rule-based): communities, property details, money,
criteria and which analyses are needed. With an LLM key, llm.py can refine this, but the
result has the same structure and is checked the same way."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

_SCOPE_WORDS = (
    "property", "properties", "apartment", "flat", "villa", "townhouse", "studio", "bedroom", "rent", "rental",
    "yield", "price", "value", "valuation", "worth", "market", "community", "communities", "invest", "investment",
    "cash flow", "cpi", "inflation", "transaction", "sale", "sales", "sq ft", "square feet", "sqft", "dubai",
    "return", "mortgage", "aed", "real estate", "buy", "tenant",
)  # fmt: skip
_OUT_OF_SCOPE = (
    "bitcoin", "crypto", "stock", "weather", "football", "recipe", "lottery", "visa", "guarantee", "guaranteed",
)  # fmt: skip
_LEAD_VERBS = {
    "analyse", "analyze", "compare", "estimate", "show", "identify", "what", "how", "is", "should", "find", "give",
    "calculate", "tell", "which", "can", "list", "and", "vs", "versus", "between", "for", "the", "in", "of", "a",
    # property and market words that open a sentence ("Price trends in ...", "Villa in ...")
    "price", "prices", "villa", "villas", "apartment", "apartments", "flat", "flats", "studio", "townhouse",
    "rent", "rents", "rental", "yield", "yields", "market", "average", "median", "my", "our", "if", "would",
    "do", "does", "are", "was", "were", "has", "have", "will", "we",
}  # fmt: skip
_NOT_PLACES = {"AED", "CPI", "DLD", "UAE", "I", "AI", "SQ", "FT"}


@dataclass
class Intent:
    question: str
    supported: bool
    reason: str | None = None
    communities: list[str] = field(default_factory=list)
    citywide: bool = False
    property_type: str | None = None
    bedrooms: int | None = None
    size_sqft: float | None = None
    price_aed: float | None = None
    annual_rent_aed: float | None = None
    min_yield_pct: float | None = None
    years: int | None = None
    analyses: list[str] = field(default_factory=list)  # research, valuation, rental, market

    def to_dict(self) -> dict:
        return asdict(self)


_CURRENCY = r"(?:aed|dhs?|dirhams?)"
_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_SCALE = r"(?:million|mn|m|k|thousand)"
# An amount is money when it carries a currency (before or after) or a scale word, or when it is a
# bare number of at least 10,000 (sizes in sq ft and four-digit years are excluded by the caller).
_AMOUNT = re.compile(
    rf"(?P<pre>{_CURRENCY}\s*)?(?P<num>{_NUMBER})\s*(?P<scale>{_SCALE}\b)?\s*(?P<post>{_CURRENCY}\b)?",
    re.I,
)
# "rental yield" or "rental return" names an analysis, not a rent amount.
_RENT_CONTEXT = re.compile(
    r"\brent(?:ed|s|al|ing)?\b(?!\s+(?:yield|return|income|analysis))|\blease[ds]?\b|\btenants?\b", re.I
)
_MONTHLY = re.compile(r"^\s*(?:a|per|each|/)\s*month|^\s*monthly", re.I)


@dataclass
class _Amount:
    value: float
    start: int
    end: int


def _amounts(text: str) -> list[_Amount]:
    out = []
    for m in _AMOUNT.finditer(text):
        raw = m.group("num")
        value = float(raw.replace(",", ""))
        scale = (m.group("scale") or "").lower()
        has_currency = bool(m.group("pre") or m.group("post"))
        # Rents are often small bare numbers ("renting at 4,500 per month").
        rent_nearby = bool(_RENT_CONTEXT.search(text[max(0, m.start() - 40) : m.start()]))
        if not (has_currency or scale or value >= 10_000 or (rent_nearby and value >= 1_000)):
            continue
        tail = text[m.end() : m.end() + 14].lower()
        if re.match(r"\s*(?:sq|square|bed|br\b|%|years?)", tail):
            continue
        value *= 1_000_000 if scale in ("million", "mn", "m") else 1_000 if scale in ("k", "thousand") else 1
        if _MONTHLY.match(text[m.end() :]):
            value *= 12  # "8,000 a month" -> annual
        out.append(_Amount(value, m.start(), m.end()))
    return out


def _money(text: str) -> float | None:
    """The first amount in `text` (kept for callers that need one figure)."""
    found = _amounts(text)
    return found[0].value if found else None


def _price_and_rent(text: str) -> tuple[float | None, float | None]:
    """Rent: the amount nearest after a rent word in the same clause. Price: the largest other amount."""
    amounts = _amounts(text)
    rent = None
    best_gap = 41  # characters between a rent word and the amount after it
    for word in _RENT_CONTEXT.finditer(text):
        for a in amounts:
            gap = a.start - word.end()
            if 0 <= gap < best_gap:
                rent, best_gap = a, gap
    others = [a for a in amounts if a is not rent]
    price = max(others, key=lambda a: a.value) if others else None
    return (price.value if price else None), (rent.value if rent else None)


def _communities(question: str) -> list[str]:
    """Capitalised place names ("Dubai Marina", "JVC", "Business Bay"); the city alone is not a community."""
    tokens = re.findall(r"[A-Za-z][A-Za-z'\-]*|[^\sA-Za-z]+", question)
    names, current = [], []
    for tok in tokens:
        is_name = tok[:1].isupper() and tok.lower() not in _LEAD_VERBS and tok.upper() not in _NOT_PLACES
        if is_name:
            current.append(tok)
        else:
            if current:
                names.append(" ".join(current))
            current = []
    if current:
        names.append(" ".join(current))
    out = []
    for n in names:
        if n.lower() in ("dubai", "uae"):
            continue
        if n not in out:
            out.append(n)
    return out


def parse(question: str) -> Intent:
    q = question.strip()
    low = q.lower()
    if any(w in low for w in _OUT_OF_SCOPE) or not any(w in low for w in _SCOPE_WORDS):
        return Intent(
            q,
            False,
            "This analyst answers questions about Dubai property records: market history, valuations, rents, "
            "yields and inflation. It cannot answer this question or promise returns.",
        )
    intent = Intent(q, True)
    intent.communities = _communities(q)
    intent.citywide = not intent.communities
    if re.search(r"\bvillas?\b|townhouse", low):
        intent.property_type = "Villa"
    elif re.search(r"apartment|flat|studio|\bunit\b", low):
        intent.property_type = "Unit"
    m = re.search(r"(\d+)\s*[- ]?(?:bed(?:room)?s?|br)\b", low)
    intent.bedrooms = 0 if "studio" in low else int(m.group(1)) if m else None
    m = re.search(r"([\d][\d,]*(?:\.\d+)?)\s*(?:square feet|sq\.?\s?ft|sqft|square foot)", low)
    intent.size_sqft = float(m.group(1).replace(",", "")) if m else None
    intent.price_aed, intent.annual_rent_aed = _price_and_rent(low)
    m = re.search(r"(?:at least|minimum|min\.?|above)\s*(\d+(?:\.\d+)?)\s*%\s*(?:gross\s*|net\s*)?yield", low)
    intent.min_yield_pct = float(m.group(1)) if m else None
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10}
    m = re.search(r"(?:past|last)\s*(\d+|one|two|three|four|five|ten)\s*years?", low)
    intent.years = (int(m.group(1)) if m.group(1).isdigit() else words[m.group(1)]) if m else None

    wants = []
    if intent.communities or intent.citywide:
        wants.append("research")
    if re.search(r"estimate|valu|worth|how much is", low) and (intent.size_sqft or intent.bedrooms is not None):
        wants.append("valuation")
    if re.search(r"rent|yield|cash ?flow|return|invest", low):
        wants.append("rental")
    if re.search(r"market|trend|histor|median|activity|price per|transaction|inflation|cpi|change|compare", low):
        wants.append("market")
    intent.analyses = wants or ["research"]
    return intent
