"""Choose vault entries for a job and shape them into a resume that fits its page (or two)."""
import copy
from typing import Any, Dict, List, Optional, Tuple

from .document import style_of
from .layout import Page, best_fit
from .matching import extract_keywords, item_text, rank
from .text import contains_term, new_numbers, plain
from .vault import VaultError, ensure_shape, tiers_for

MAX_EXPERIENCES, MAX_PROJECTS, MAX_SKILL_ROWS, MAX_COURSE_ROWS, MAX_EXTRAS = 3, 4, 4, 2, 2
EXTRA_SECTIONS = ("patents_certifications", "pors_achievements", "awards_medals")
LABELS = {"ai_ml": "AI & Machine Learning", "frameworks_web": "Frameworks & Web", "quant_methods": "Quantitative Methods",
          "data_systems": "Data Systems", "computing_ai": "Computing & AI"}
PLAN_KEYS = {"summary", "projects", "experiences", "tiers", "bullets", "skills", "keywords", "headline", "style"}


def label(key: str) -> str:
    if key in LABELS:
        return LABELS[key]
    # Leave a name the person typed ("AI Tools") alone; tidy identifiers ("web_tools").
    if any(c.isupper() for c in key) or " " in key:
        return key
    small = ("and", "of", "for", "in")
    return " ".join(w if w in small and i else w.capitalize() for i, w in enumerate(key.replace("_", " ").split()))


def _by_id(items: List[Dict[str, Any]], ids: List[str], section: str) -> List[Dict[str, Any]]:
    index = {str(item["id"]): item for item in items}
    unknown = [i for i in ids if str(i) not in index]
    if unknown:
        raise VaultError(f"plan.{section} has ids that are not in the vault: {', '.join(map(str, unknown))}. Known ids: {', '.join(index) or 'none'}.")
    return [index[str(i)] for i in ids]


def _rows(groups: Dict[str, List[str]], query: str, keywords: List[str], limit: int, wanted: Optional[List[str]] = None) -> List[Dict[str, str]]:
    """Skill or coursework rows, most relevant first, with matching entries moved to the front of each row."""
    entries = [{"key": k, "values": [plain(v) for v in values if plain(v)]} for k, values in groups.items()]
    entries = [e for e in entries if e["values"]]
    if wanted:
        lookup = {**{e["key"].lower(): e for e in entries}, **{label(e["key"]).lower(): e for e in entries}}
        unknown = [w for w in wanted if str(w).lower() not in lookup]
        if unknown:
            raise VaultError(f"plan.skills has groups that are not in the vault: {', '.join(unknown)}. Known groups: {', '.join(groups)}.")
        chosen = [lookup[str(w).lower()] for w in wanted]
    else:
        ranked = rank(query, entries, keywords, lambda e: f"{label(e['key'])} {' , '.join(e['values'])}")
        chosen = [r["item"] for r in ranked][:limit]
    return [
        {"category": label(e["key"]), "entries": ", ".join(sorted(e["values"], key=lambda v: not any(contains_term(k, v) for k in keywords)))}
        for e in chosen
    ]


def _check_plan(plan: Any) -> Dict[str, Any]:
    if plan is None:
        return {}
    if not isinstance(plan, dict):
        raise VaultError("The plan must be a JSON object.")
    unknown = set(plan) - PLAN_KEYS
    if unknown:
        raise VaultError(f"Unknown plan field(s): {', '.join(sorted(unknown))}. Allowed: {', '.join(sorted(PLAN_KEYS))}.")
    for key, kind in (("projects", list), ("experiences", list), ("skills", list), ("keywords", list), ("tiers", dict), ("bullets", dict), ("style", dict), ("summary", str), ("headline", str)):
        if key in plan and not isinstance(plan[key], kind):
            raise VaultError(f"plan.{key} must be {'a list' if kind is list else 'an object' if kind is dict else 'text'}.")
    for item_id, tier in (plan.get("tiers") or {}).items():
        if str(tier) not in ("1", "2", "3"):
            raise VaultError(f"plan.tiers.{item_id} must be 1, 2 or 3.")
    for item_id, bullets in (plan.get("bullets") or {}).items():
        if not isinstance(bullets, list) or not bullets or not all(isinstance(b, str) and plain(b) for b in bullets):
            raise VaultError(f"plan.bullets.{item_id} must be a list of non-empty strings.")
    return plan


def unsupported_figures(vault: Dict[str, Any], plan: Dict[str, Any]) -> List[str]:
    """Figures in rewritten text that the vault does not contain. These would be invented claims."""
    items = {str(i["id"]): i for s in ("experiences", "projects") for i in vault[s]}
    problems = []
    for item_id, bullets in (plan.get("bullets") or {}).items():
        if str(item_id) not in items:
            raise VaultError(f'plan.bullets uses the id "{item_id}", which is not in the vault.')
        source = items[str(item_id)]
        sources = [item_text(source), source.get("duration", "")]
        for bullet in bullets:
            extra = new_numbers(bullet, sources)
            if extra:
                problems.append(f'{item_id}: {", ".join(extra)} in "{plain(bullet)}"')
    if plain(plan.get("summary")):
        everything = [str(v) for s in ("education", "experiences", "projects", "patents_certifications", "pors_achievements", "awards_medals", "other")
                      for i in vault[s] for v in (item_text(i), i.get("duration", ""), i.get("gpa", ""), i.get("degree", ""))]
        extra = new_numbers(plan["summary"], everything)
        if extra:
            problems.append(f'summary: {", ".join(extra)} in "{plain(plan["summary"])}"')
    return problems


def tailor(vault: Dict[str, Any], job_text: str = "", role: str = "", company: str = "", plan: Any = None) -> Dict[str, Any]:
    """Pick and order content. Returns {"resume", "keywords", "ranking", "pinned"}."""
    vault, plan = ensure_shape(vault), _check_plan(plan)
    problems = unsupported_figures(vault, plan)
    if problems:
        raise VaultError(
            "These figures are not in the vault, so they were not used:\n  - " + "\n  - ".join(problems)
            + "\nIf they are true, add them to the vault entry first."
        )
    info = vault["personal_info"]
    scale = 2 if str((plan.get("style") or {}).get("pages")) == "2" else 1  # two pages hold about twice as much
    keywords = [str(k) for k in plan.get("keywords") or []] or extract_keywords(f"{role}. {job_text}")
    query = f"{role} {role} {job_text} {' '.join(keywords)}"

    ranking, chosen = {}, {}
    for section, limit in (("experiences", MAX_EXPERIENCES), ("projects", MAX_PROJECTS)):
        ranked = rank(query, vault[section], keywords)
        ranking[section] = ranked
        if section in plan:
            chosen[section] = _by_id(vault[section], plan[section], section)
        else:
            chosen[section] = [r["item"] for r in ranked[:limit * scale]]
            if section == "experiences":  # keep the person's own (date) order
                chosen[section].sort(key=vault[section].index)

    tiers, overrides = {str(k): str(v) for k, v in (plan.get("tiers") or {}).items()}, {str(k): v for k, v in (plan.get("bullets") or {}).items()}

    def shape(item: Dict[str, Any], position: int, fields: Tuple[str, ...]) -> Dict[str, Any]:
        item_id = str(item["id"])
        options = tiers_for(item)
        tier = tiers.get(item_id) or ("3" if position == 0 else "2")
        if item_id in overrides:
            options = {str(n): overrides[item_id][:n] for n in (1, 2, 3)} if item_id in tiers else {str(n): overrides[item_id] for n in (1, 2, 3)}
        return {"id": item_id, **{f: item.get(f, "") for f in fields}, "selected_tier": tier, "bullets": list(options[tier]), "_tiers": options}

    extras = {}
    for section in EXTRA_SECTIONS:
        extras[section] = [r["item"] for r in rank(query, vault[section], keywords)[:MAX_EXTRAS * scale]]

    title = f"{role}, {company}" if role and company else role or company
    resume = {
        "target_title": title,
        "company": company,
        "role": role,
        "summary": plan.get("summary", info.get("summary", "")),
        "headline": plan.get("headline", info.get("headline", "")),
        "style": plan.get("style") or {},
        "personal_info": vault["personal_info"],
        "education": vault["education"],
        "coursework": _rows(vault["coursework"], query, keywords, MAX_COURSE_ROWS * scale),
        "skills": _rows(vault["skills"], query, keywords, MAX_SKILL_ROWS * scale, plan.get("skills")),
        "experiences": [shape(e, i, ("role", "company", "duration", "location")) for i, e in enumerate(chosen["experiences"])],
        "projects": [shape(p, i, ("title", "context")) for i, p in enumerate(chosen["projects"])],
        **extras,
        "other": vault["other"],
    }
    return {"resume": resume, "keywords": keywords, "ranking": ranking, "pinned": set(tiers) | set(overrides)}


def _name(item: Dict[str, Any]) -> str:
    return plain(item.get("title") or f"{item.get('role', '')} at {item.get('company', '')}")


def fit_one_page(resume: Dict[str, Any], paper: str = "a4", pinned=frozenset(), allow_trim: bool = True) -> Tuple[Dict[str, Any], Page, List[str]]:
    """Make the resume fit its page, or two if its style allows two: type size first, then fewer bullets, then fewer entries.

    Returns (resume, page, changes). `changes` says in plain words what was cut.
    """
    resume = copy.deepcopy(resume)
    changes: List[str] = []
    hidden = style_of(resume)["hidden"]  # cutting these would gain nothing

    def fuller() -> bool:
        """Give an entry one more bullet if the page has clear space for it."""
        for item in [*resume["experiences"], *resume["projects"]]:
            tier = int(item["selected_tier"])
            options = item.get("_tiers") or {}
            if tier < 3 and item["id"] not in pinned and len(options.get(str(tier + 1), [])) > len(item["bullets"]):
                before = (item["selected_tier"], item["bullets"])
                item["selected_tier"], item["bullets"] = str(tier + 1), list(options[str(tier + 1)])
                trial = best_fit(resume, paper)
                if trial.fill <= 1 and trial.font_size >= 10:
                    return True
                item["selected_tier"], item["bullets"] = before
        return False

    def smaller() -> bool:
        for floor in (2, 1):  # everything to two bullets before anything goes to one
            for item in [i for key in ("projects", "experiences") if key not in hidden for i in reversed(resume[key])]:
                if item["id"] not in pinned and len(item["bullets"]) > floor:
                    item["selected_tier"] = str(floor)
                    item["bullets"] = list((item.get("_tiers") or {}).get(str(floor)) or item["bullets"])[:floor]
                    changes.append(f"{_name(item)}: cut to {floor} bullet{'s' if floor > 1 else ''}")
                    return True
        for key, words in (("coursework", "a coursework row"), ("awards_medals", "an award"), ("pors_achievements", "an achievement"), ("patents_certifications", "a certification")):
            if key not in hidden and len(resume.get(key) or []) > 1:
                dropped = resume[key].pop()
                changes.append(f"Left out {words}: {plain(dropped.get('category') or dropped.get('title'))}")
                return True
        for key, keep in (("projects", 2), ("experiences", 2)):
            loose = [i for i in resume[key] if i["id"] not in pinned]
            if key not in hidden and len(resume[key]) > keep and loose:
                resume[key].remove(loose[-1])
                changes.append(f"Left out: {_name(loose[-1])}")
                return True
        if "skills" not in hidden and len(resume["skills"]) > 3:
            changes.append(f"Left out a skills row: {resume['skills'].pop()['category']}")
            return True
        return False

    page = best_fit(resume, paper)
    if page.fill <= 1:
        while page.font_size >= 10 and fuller():
            page = best_fit(resume, paper)
    while page.fill > 1 and allow_trim and smaller():
        page = best_fit(resume, paper)
    for section in ("experiences", "projects"):
        for item in resume[section]:
            item.pop("_tiers", None)
    return resume, page, changes
