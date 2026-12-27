"""What a resume contains, in order, and how it should look.

Every output format draws from `outline`, so section order, titles, hidden
sections and templates behave the same in each of them.
"""
import re
from typing import Any, Dict, List, Tuple

from .text import grade_label, plain

TITLES = {
    "summary": "Summary", "education": "Education", "coursework": "Relevant Coursework", "skills": "Skills", "experiences": "Experience",
    "projects": "Projects", "patents_certifications": "Patents & Certifications", "pors_achievements": "Leadership & Achievements", "awards_medals": "Awards",
}

# align: header text. heading: rule under the title, centered with a rule, or plain. band: colored block behind the header.
TEMPLATES: Dict[str, Dict[str, Any]] = {
    "classic": {"name": "Classic", "font": "serif", "align": "center", "heading": "rule", "band": False, "accent": "#000000"},
    "modern": {"name": "Modern", "font": "sans", "align": "left", "heading": "rule", "band": False, "accent": "#1746d1"},
    "executive": {"name": "Executive", "font": "serif", "align": "center", "heading": "centered", "band": False, "accent": "#1f3a5f"},
    "minimal": {"name": "Minimal", "font": "sans", "align": "left", "heading": "plain", "band": False, "accent": "#3b4250"},
    "banner": {"name": "Banner", "font": "sans", "align": "left", "heading": "rule", "band": True, "accent": "#0f5c5c"},
}


def style_of(resume: Dict[str, Any]) -> Dict[str, Any]:
    """The resume's style with every value checked, so bad input can never break a page."""
    given = resume.get("style") if isinstance(resume.get("style"), dict) else {}
    template = given.get("template") if given.get("template") in TEMPLATES else "classic"
    style = dict(TEMPLATES[template], template=template)
    if given.get("font") in ("serif", "sans"):
        style["font"] = given["font"]
    if re.fullmatch(r"#[0-9a-fA-F]{6}", str(given.get("accent") or "")):
        style["accent"] = str(given["accent"]).lower()
    style["pages"] = 2 if str(given.get("pages")) == "2" else 1
    for key in ("order", "hidden"):
        style[key] = [str(k) for k in given[key]] if isinstance(given.get(key), list) else []
    titles = given.get("titles") if isinstance(given.get("titles"), dict) else {}
    style["titles"] = {str(k): plain(v) for k, v in titles.items() if plain(v)}
    return style


def rgb(color: str) -> Tuple[float, float, float]:
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _item(label: Any, text: Any) -> Dict[str, Any]:
    return {"kind": "item", "label": plain(label), "text": text or ""}


def _entry(title: Any, date: Any = "", subtitle: Any = "", place: Any = "", context: Any = "", bullets: Any = None) -> Dict[str, Any]:
    return {"kind": "entry", "title": plain(title), "date": plain(date), "subtitle": plain(subtitle), "place": plain(place), "context": plain(context),
            "bullets": [b for b in bullets or [] if plain(b)]}


def all_sections(resume: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every section that has content, in its usual order: {"key", "title", "blocks"}."""
    def rows(key: str) -> List[Dict[str, Any]]:
        return [i for i in resume.get(key) or [] if isinstance(i, dict)]

    blocks: Dict[str, List[Dict[str, Any]]] = {
        "summary": [{"kind": "text", "text": resume["summary"]}] if plain(resume.get("summary")) else [],
        "education": [_entry(e.get("institution"), e.get("duration"), " | ".join(filter(None, [plain(e.get("degree")), grade_label(e.get("gpa"))])), e.get("location"))
                      for e in rows("education")],
        "coursework": [_item(e.get("category"), e["entries"]) for e in rows("coursework") if plain(e.get("entries"))],
        "skills": [_item(e.get("category"), e["entries"]) for e in rows("skills") if plain(e.get("entries"))],
        "experiences": [_entry(e.get("role"), e.get("duration"), e.get("company"), e.get("location"), bullets=e.get("bullets")) for e in rows("experiences")],
        "projects": [_entry(p.get("title"), context=p.get("context"), bullets=p.get("bullets")) for p in rows("projects")],
        "patents_certifications": [_item(", ".join(filter(None, [plain(c.get("type")), plain(c.get("title"))])), c.get("details")) for c in rows("patents_certifications")],
        "pors_achievements": [_item(a.get("title"), a.get("details")) for a in rows("pors_achievements")],
        "awards_medals": [_item(a.get("title"), a.get("details")) for a in rows("awards_medals")],
    }
    titles = dict(TITLES)
    for item in rows("other"):  # the person's own sections, such as Publications or Languages
        name = plain(item.get("section")) or "Other"
        titles[f"other:{name}"] = name
        blocks.setdefault(f"other:{name}", []).append(_item(item.get("title"), item.get("details")))
    return [{"key": key, "title": titles[key], "blocks": found} for key, found in blocks.items() if found]


def visible(resume: Dict[str, Any]) -> Dict[str, Any]:
    """The resume without the sections the person has hidden."""
    hidden = set(style_of(resume)["hidden"])
    out = {k: v for k, v in resume.items() if k not in hidden}
    if out.get("other"):
        out["other"] = [i for i in out["other"] if f"other:{plain(i.get('section')) or 'Other'}" not in hidden]
    return out


def arranged(resume: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every section with content in the chosen order, with its "title", its "usual" title and whether it is "hidden"."""
    style = style_of(resume)
    sections = {s["key"]: s for s in all_sections(resume)}
    order = [k for k in dict.fromkeys(style["order"]) if k in sections]
    # A section the saved order does not mention goes after the one it usually follows.
    usual = list(sections)
    for index, key in enumerate(usual):
        if key not in order:
            before = next((k for k in reversed(usual[:index]) if k in order), None)
            order.insert(order.index(before) + 1 if before else 0, key)
    return [{**sections[k], "usual": sections[k]["title"], "title": style["titles"].get(k, sections[k]["title"]), "hidden": k in style["hidden"]} for k in order]


def outline(resume: Dict[str, Any]) -> Dict[str, Any]:
    """{"name", "headline", "contact": [(text, link)], "sections"} as they should appear."""
    info = resume.get("personal_info") or {}
    email = plain(info.get("email"))
    contact = [(email, f"mailto:{email}")] if email else []
    contact += [(plain(info[k]), "") for k in ("phone", "location") if plain(info.get(k))]
    contact += [(label, plain(info[k])) for k, label in (("linkedin", "LinkedIn"), ("github", "GitHub"), ("website", "Portfolio")) if plain(info.get(k))]
    return {
        "name": plain(info.get("name")),
        "headline": plain(resume.get("headline")),
        "contact": contact,
        "sections": [s for s in arranged(resume) if not s["hidden"]],
    }
