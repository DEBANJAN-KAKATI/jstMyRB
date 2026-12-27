"""Resume readiness score (0-100).

This is a transparent checklist, not the score of any real applicant tracking
system: those vendors do not publish one.
"""
from typing import Any, Dict, List, Optional

from .critic import has_metric, has_strong_verb, weak_opener
from .document import visible
from .text import contains_term, plain

MAX_POINTS = {"keywords": 35, "metrics": 25, "action_verbs": 20, "formatting": 20}
METRIC_TARGET = 0.7  # share of bullets with a number that earns full marks


def _skill_text(skills: Any) -> List[str]:
    if isinstance(skills, dict):
        return [f"{k} {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in skills.items()]
    parts = []
    for entry in skills or []:
        if isinstance(entry, dict):
            listed = entry.get("entries", entry.get("skills", ""))
            parts.append(f"{entry.get('category', '')} {', '.join(map(str, listed)) if isinstance(listed, list) else listed}")
        else:
            parts.append(str(entry))
    return parts


def resume_text(resume: Dict[str, Any]) -> str:
    """All visible text of a tailored resume, for keyword checks."""
    resume = visible(resume)
    parts = [resume.get("summary", ""), resume.get("headline", ""), *_skill_text(resume.get("skills")), *_skill_text(resume.get("coursework"))]
    for section in ("education", "experiences", "projects", "patents_certifications", "pors_achievements", "awards_medals", "other"):
        for item in resume.get(section) or []:
            parts += [item.get(k, "") for k in ("institution", "degree", "role", "company", "title", "context", "type", "details", "section")]
            parts += item.get("bullets") or []
    return " . ".join(plain(p) for p in parts if p)


def score(resume: Dict[str, Any], keywords: Optional[List[str]] = None) -> Dict[str, Any]:
    resume = visible(resume)
    info = resume.get("personal_info") or {}
    bullets = [b for s in ("experiences", "projects") for item in resume.get(s) or [] for b in item.get("bullets") or [] if plain(b)]
    suggestions: List[str] = []
    points: Dict[str, Optional[int]] = {}

    # Keywords: only scored when there is a job to compare with.
    keywords = list(dict.fromkeys(k for k in keywords or [] if plain(k)))
    text = resume_text(resume)
    matched = [k for k in keywords if contains_term(k, text)]
    missing = [k for k in keywords if k not in matched]
    if keywords:
        points["keywords"] = round(MAX_POINTS["keywords"] * len(matched) / len(keywords))
        if missing:
            suggestions.append(f"The job mentions {', '.join(missing[:6])}. Add any you genuinely have.")
    else:
        points["keywords"] = None

    measured = [b for b in bullets if has_metric(b)]
    share = len(measured) / len(bullets) if bullets else 0
    points["metrics"] = round(MAX_POINTS["metrics"] * min(1, share / METRIC_TARGET))
    if bullets and share < METRIC_TARGET:
        suggestions.append(f"{len(measured)} of {len(bullets)} bullets have a measurable result. Aim for {METRIC_TARGET:.0%}.")

    strong = [b for b in bullets if has_strong_verb(b)]
    points["action_verbs"] = round(MAX_POINTS["action_verbs"] * len(strong) / len(bullets)) if bullets else 0
    for phrase in dict.fromkeys(filter(None, map(weak_opener, bullets))):
        suggestions.append(f'Replace the opener "{phrase}" with what you did.')
    if bullets and len(strong) < len(bullets) and not any("opener" in s for s in suggestions):
        suggestions.append(f"{len(bullets) - len(strong)} bullet(s) do not start with an action verb.")

    checks = [
        (bool(plain(info.get("name")) and plain(info.get("email")) and plain(info.get("phone"))), 5, "Add your name, email and phone to the header."),
        (bool(resume.get("education")), 5, "Add an education section."),
        (bool(bullets), 5, "Add experience or projects with bullets."),
        (bool(resume.get("skills")), 5, "Add a skills section."),
    ]
    points["formatting"] = sum(value for ok, value, _ in checks if ok)
    suggestions += [advice for ok, _, advice in checks if not ok]

    counted = {k: v for k, v in points.items() if v is not None}
    total = round(100 * sum(counted.values()) / sum(MAX_POINTS[k] for k in counted))
    grade, status = next(
        (g, s) for floor, g, s in ((90, "A+", "Excellent"), (80, "A", "Strong"), (70, "B", "Good"), (55, "C", "Needs work"), (0, "D", "Weak"))
        if total >= floor
    )
    return {
        "total_score": total,
        "grade": grade,
        "status": status,
        "keywords_scored": bool(keywords),
        "breakdown": points,
        "max": dict(MAX_POINTS),
        "matched_keywords": matched,
        "missing_keywords": missing,
        "suggestions": suggestions[:6],
    }
