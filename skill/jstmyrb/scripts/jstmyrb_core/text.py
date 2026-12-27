"""Text helpers shared by matching, scoring and rendering.

Vault text may contain <b>...</b> (or <strong>) for emphasis and HTML entities.
Everything else is treated as literal text, so "latency <5ms" stays intact.
"""
import html
import re
from typing import Iterable, List, Set, Tuple

_INLINE_TAG = re.compile(r"</?(?:b|strong|i|em|u)\s*>|<br\s*/?>", re.IGNORECASE)
_BOLD_OPEN = re.compile(r"<(?:b|strong)\s*>", re.IGNORECASE)
_BOLD_CLOSE = re.compile(r"</(?:b|strong)\s*>", re.IGNORECASE)

STOPWORDS = frozenset(
    """a about above across after again all also am an and any are as at be because been before being below between
    both but by can could did do does doing down during each etc few for from further had has have having he her here
    him his how i if in into is it its itself just may me more most must my no nor not of off on once only or other our
    out over own per same she should so some such than that the their them then there these they this those through to
    too under until up us very was we were what when where which while who whom why will with within without would you
    your able apply applicant applicants candidate candidates company day days degree description duties employer
    equal environment experience experienced good great help ideal including job join knowledge like look looking new
    offer opportunity plus preferred qualification qualifications related required requirement requirements
    responsibilities responsibility role skill skills strong team teams using well work working year years""".split()
)

# Different spellings of the same skill. Keys and values are lower case.
ALIASES = {
    "js": "javascript", "ts": "typescript", "golang": "go", "postgres": "postgresql", "k8s": "kubernetes",
    "node": "node.js", "nodejs": "node.js", "reactjs": "react", "react.js": "react", "nextjs": "next.js",
    "vuejs": "vue", "vue.js": "vue", "sklearn": "scikit-learn", "tf": "tensorflow", "ml": "machine learning",
    "nlp": "natural language processing", "ci cd": "ci/cd", "cicd": "ci/cd", "gcp": "google cloud",
    "llms": "llm", "large language models": "llm", "amazon web services": "aws", "powerbi": "power bi",
    "rest": "rest api", "rest apis": "rest api", "restful": "rest api", "restful apis": "rest api",
    "microsoft excel": "excel", "ab testing": "a/b testing",
}


def plain(value: object) -> str:
    """Text without emphasis tags, with entities decoded and spaces collapsed."""
    text = html.unescape(_INLINE_TAG.sub("", "" if value is None else str(value)))
    return re.sub(r"\s+", " ", text).strip()


def runs(value: object) -> List[Tuple[str, bool]]:
    """Split marked-up text into (text, is_bold) pieces."""
    out: List[Tuple[str, bool]] = []
    source = re.sub(r"\s+", " ", "" if value is None else str(value)).strip()
    bold, pos = 0, 0
    for match in _INLINE_TAG.finditer(source):
        piece = html.unescape(source[pos:match.start()])
        if piece:
            out.append((piece, bold > 0))
        tag = match.group(0)
        if _BOLD_OPEN.fullmatch(tag):
            bold += 1
        elif _BOLD_CLOSE.fullmatch(tag):
            bold = max(0, bold - 1)
        elif tag.lower().startswith("<br"):
            out.append((" ", bold > 0))
        pos = match.end()
    tail = html.unescape(source[pos:])
    if tail:
        out.append((tail, bold > 0))
    return out


def safe_inline(value: object) -> str:
    """HTML in which only <b> survives; everything else is escaped."""
    return "".join(
        f"<b>{html.escape(piece)}</b>" if bold else html.escape(piece) for piece, bold in runs(value)
    )


def _stem(token: str) -> str:
    """Fold simple plurals so 'pipelines' matches 'pipeline'."""
    if len(token) > 4 and token.isalpha() and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def tokenize(value: object) -> List[str]:
    """Lower-case search tokens. Keeps c++, c#, node.js and also splits hyphenated words."""
    tokens: List[str] = []
    for raw in re.findall(r"[a-z0-9][a-z0-9+#.\-/]*", plain(value).lower()):
        word = raw.strip(".-/")
        if not word:
            continue
        parts = [word]
        if re.search(r"[-/]", word):
            parts += [p.strip(".") for p in re.split(r"[-/]", word)]
        for part in parts:
            part = ALIASES.get(part, part)
            for piece in part.split() if " " in part else [part]:
                if len(piece) > 1 and piece not in STOPWORDS:
                    tokens.append(_stem(piece))
    return tokens


# One-letter languages and everyday words need the capitalised form to count.
_CASE_SENSITIVE = {
    "c": re.compile(r"(?<![\w+#.&/-])C(?![\w+#&'’-])"),
    "r": re.compile(r"(?<![\w+#.&/-])R(?![\w+#&'’-])"),
    "go": re.compile(r"(?<![\w-])(?:Golang|golang|Go(?=\s*(?:[,;)/|.]|and\b|or\b|developer|engineer|services?|$)))"),
}


def _variants(term: str) -> Set[str]:
    base = plain(term).lower()
    canonical = ALIASES.get(base, base)
    return {base, canonical} | {alias for alias, target in ALIASES.items() if target == canonical}


def contains_term(term: str, text: str) -> bool:
    """Whole-word, alias-aware search: 'java' does not match 'JavaScript', 'c++' works."""
    haystack = plain(text)
    lowered = haystack.lower()
    for variant in _variants(term):
        if variant in _CASE_SENSITIVE:
            if _CASE_SENSITIVE[variant].search(haystack):
                return True
            continue
        if not variant:
            continue
        pattern = re.escape(variant).replace(r"\ ", r"[\s-]+").replace(r"\-", r"[\s-]")
        plural = "s?" if variant[-1].isalpha() and not variant.endswith("s") else ""
        if re.search(rf"(?<![a-z0-9]){pattern}{plural}(?![a-z0-9+#])", lowered):
            return True
    return False


_NUMBER = re.compile(
    r"(?<![A-Za-z0-9+#.])(\d[\d,]*(?:\.\d+)?)\s*(%|percent\b|k\b|thousand\b|mn?\b|million\b|bn?\b|billion\b)?",
    re.IGNORECASE,
)
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}


def numbers(value: object) -> Set[Tuple[float, bool]]:
    """Every figure in the text as (value, is_percentage). '10k' equals '10,000'."""
    found = set()
    for match in _NUMBER.finditer(plain(value)):
        digits = match.group(1).replace(",", "")
        unit = (match.group(2) or "").lower()
        if digits:
            found.add((round(float(digits) * _SCALE.get(unit, 1), 6), unit in ("%", "percent")))
    return found


def new_numbers(candidate: str, sources: Iterable[str]) -> List[str]:
    """Figures in `candidate` that do not appear in any source text."""
    known: Set[Tuple[float, bool]] = set()
    for source in sources:
        known |= numbers(source)
    return [f"{value:g}{'%' if is_percent else ''}" for value, is_percent in sorted(numbers(candidate) - known)]


def grade_label(value: object) -> str:
    """'CGPA: 9.1' on a ten-point scale, 'GPA: 3.7 / 4.0' otherwise, '92%' as written."""
    grade = plain(value)
    if not grade or not re.match(r"\d", grade) or "%" in grade:
        return grade
    scale = re.search(r"/\s*(\d+(?:\.\d+)?)", grade)
    ten_point = float(scale.group(1)) > 5 if scale else float(re.match(r"\d+(?:\.\d+)?", grade).group(0)) > 5
    return f"{'CGPA' if ten_point else 'GPA'}: {grade}"


def slug(value: object, fallback: str = "item") -> str:
    return re.sub(r"[^a-z0-9]+", "_", plain(value).lower()).strip("_")[:48] or fallback
