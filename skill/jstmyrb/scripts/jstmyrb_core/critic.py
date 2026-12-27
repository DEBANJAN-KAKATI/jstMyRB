"""Check a bullet against the XYZ pattern: did X, measured by Y, by doing Z."""
import re
from typing import Any, Dict

from .text import plain

STRONG_VERBS = frozenset(
    """accelerated achieved administered advised analysed analyzed architected assembled audited authored automated
    balanced benchmarked boosted built calibrated captured championed closed coached coded collected compiled composed
    computed conceived conducted configured consolidated constructed containerized converted coordinated created curated
    cut debugged decreased defined delivered deployed derived designed detected developed devised diagnosed directed
    discovered doubled drafted drove earned edited eliminated enabled engineered enhanced established estimated evaluated
    executed expanded extracted fabricated facilitated forecast forecasted formulated founded generated grew guided
    halved headed identified implemented improved increased initiated instrumented integrated introduced invented
    investigated launched led leveraged localized maintained managed mapped mentored migrated minimized modeled modelled
    modernized monitored negotiated optimised optimized orchestrated organised organized overhauled partnered performed
    piloted pioneered planned predicted prepared presented prevented prioritized processed produced programmed proposed
    prototyped proved published quantified raised ranked rebuilt recovered redesigned reduced refactored refined
    removed reorganized replaced reported researched resolved restructured revamped reviewed saved scaled scheduled
    secured shipped simplified simulated solved spearheaded specified standardized steered streamlined strengthened
    structured supervised surveyed synthesized taught tested tracked trained transformed translated tripled tuned unified
    upgraded validated visualized won wrote""".split()
)

WEAK_OPENERS = (
    "responsible for", "worked on", "worked with", "worked as", "helped", "assisted", "participated in", "involved in",
    "handled", "attempted", "tried", "learned", "was part of", "tasked with", "in charge of", "duties included",
)

# Regular past tenses count as action verbs, except these.
NOT_VERBS = frozenset("used based located skilled experienced interested motivated dedicated varied related need speed indeed".split())

# %, money, multipliers, or a count. Years and version numbers (C++20, Python 3) do not count.
_METRIC = re.compile(
    r"\d(?:[\d,.]*)\s*(?:%|percent\b|x\b|×)"
    r"|(?:[$€£₹]|rs\.?\s|inr\s|usd\s)\s*\d"
    r"|(?:top|#|rank(?:ed)?)\s*\d+"
    r"|(?<![\w+#.\-])(?!(?:19|20)\d{2}\b)\d[\d,]*(?:\.\d+)?\s*(?:k|m|b|bn|mn)?\+?\s*"
    r"(?:-\s*)?(?:ms|µs|μs|us|ns|s|sec|second|minute|min|hour|hr|day|week|month|user|customer|client|request|record|row|"
    r"image|file|document|report|paper|team|people|student|member|engineer|project|site|store|country|countries|city|"
    r"cities|transaction|order|point|bps|gb|tb|mb|kb|ticket|test|page|query|queries|model|feature|event|message|sample|"
    r"participant|competitor|dataset|article|endpoint|service|node|kg|km|mw|kw|°c|k\b|m\b)"
    r"|\b(?:sub|under|over|about|nearly|~|>|<|≥|≤)[\s-]*\d"
    r"|\b\d[\d,]*\s*(?:to|→|->)\s*\d"
    r"|\b\d{1,3}(?:,\d{3})+\b|\b\d+(?:\.\d+)?[km]\+?(?!\w)|\b\d+\+",
    re.IGNORECASE,
)
_METHOD = re.compile(
    r"\b(?:by|using|with|via|through|leveraging|applying|based on|built on|integrating|combining|in (?:python|java|c\+\+|r|go|rust|sql|excel))\b",
    re.IGNORECASE,
)

MIN_CHARS, MAX_CHARS = 60, 240


def first_word(bullet: str) -> str:
    match = re.match(r"[A-Za-z\-]+", plain(bullet).lstrip("•-–* "))
    return match.group(0).lower() if match else ""


def has_strong_verb(bullet: str) -> bool:
    if weak_opener(bullet):
        return False
    # "Re-engineered" and "Co-led" count through their second half.
    word = first_word(bullet).split("-")[-1]
    return word in STRONG_VERBS or (len(word) > 4 and word.endswith("ed") and word not in NOT_VERBS)


def weak_opener(bullet: str) -> str:
    text = plain(bullet).lower()
    return next((phrase for phrase in WEAK_OPENERS if re.match(rf"{re.escape(phrase)}\b", text)), "")


def has_metric(bullet: str) -> bool:
    return bool(_METRIC.search(plain(bullet)))


def critique(bullet: str) -> Dict[str, Any]:
    text = plain(bullet)
    verb, metric, method = has_strong_verb(text), has_metric(text), bool(_METHOD.search(text))
    good_length = MIN_CHARS <= len(text) <= MAX_CHARS
    strengths, issues = [], []

    if verb:
        strengths.append(f"Opens with a strong verb: {first_word(text).capitalize()}.")
    elif weak_opener(text):
        issues.append(f'Opens with "{weak_opener(text)}". Say what you did: Built, Led, Reduced.')
    else:
        issues.append("Start with a past-tense action verb such as Built, Led or Reduced.")
    if metric:
        strengths.append("Has a measurable result.")
    else:
        issues.append("No measurable result. Add a real number if you have one: %, money, time saved, users or scale.")
    if method:
        strengths.append("Explains how it was done.")
    else:
        issues.append('Does not say how. Add the method or tools, for example "by ..." or "using ...".')
    if good_length:
        strengths.append("Length suits a one-page resume.")
    elif len(text) < MIN_CHARS:
        issues.append(f"Short ({len(text)} characters). There is room for the result or the method.")
    else:
        issues.append(f"Long ({len(text)} characters). Aim for under {MAX_CHARS} so it stays within two lines.")

    return {
        "bullet": bullet,
        "score": 30 * verb + 30 * metric + 20 * method + 20 * good_length,
        "xyz_compliant": verb and metric and method,
        "strengths": strengths,
        "issues": issues,
    }
