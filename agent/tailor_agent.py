"""Chooses vault content for a role and shapes it into resume data."""
from typing import Any, Dict, List, Optional

from agent.categories import CATEGORY_CONFIGS, detect_category, resolve_category
from agent.profile_manager import ProfileManager
from agent.skill_core import layout, matching, planner, text, vault
from agent.strategist import Strategist

DEFAULT_EXPERIENCES, DEFAULT_PROJECTS, DEFAULT_SKILL_ROWS, DEFAULT_COURSE_ROWS, DEFAULT_EXTRAS = 3, 4, 4, 2, 2


def fit_info(page: layout.Page) -> Dict[str, Any]:
    return {
        "fill": round(page.fill, 3),
        "fits": page.fill <= 1,
        "font_size": page.font_size,
        "line_height": page.line_height,
        "unsupported": sorted(page.unsupported),
    }


class TailorAgent:
    def __init__(self, profile_manager: ProfileManager, strategist: Optional[Strategist] = None):
        self.pm = profile_manager
        self.strategist = strategist

    def tailor_resume(
        self,
        category: str = "auto",
        company: str = "",
        role: str = "",
        job_text: str = "",
        tiers: Optional[Dict[str, str]] = None,
        project_ids: Optional[List[str]] = None,
        experience_ids: Optional[List[str]] = None,
        skill_groups: Optional[List[str]] = None,
        coursework_groups: Optional[List[str]] = None,
        bullets: Optional[Dict[str, List[str]]] = None,
        use_ai: bool = False,
    ) -> Dict[str, Any]:
        """Build resume data. Any list that is None is chosen automatically; ids and groups keep the order given.

        `bullets` holds wording for this resume only, by entry id. It never changes the vault.
        """
        profile = self.pm.get_all()
        tiers = tiers or {}
        chosen = resolve_category(category) or detect_category(role, job_text) or "general"
        config = CATEGORY_CONFIGS[chosen]
        job_keywords = matching.extract_keywords(f"{role}. {job_text}") if role or job_text else []
        keywords = job_keywords or config["keywords"]
        query = " ".join([role, role, job_text, *(config["keywords"] if not job_text else []), config["title"]])

        plan, notes = None, []
        if use_ai and self.strategist:
            plan = self.strategist.think_and_tailor(company, role or config["title"], job_text, profile)
            if plan and plan["rejected"]:
                notes.append("Some AI wording was left out because it added figures that are not in your vault: " + "; ".join(plan["rejected"]) + ".")
        plan = plan or {}

        def by_id(items: List[Dict[str, Any]], ids: List[str]) -> List[Dict[str, Any]]:
            index = {item["id"]: item for item in items}
            return [index[i] for i in dict.fromkeys(ids) if i in index]

        def best(section: str, preferred: List[str], limit: int) -> List[Dict[str, Any]]:
            scored = []
            for entry in matching.rank(query, profile[section], keywords):
                item = entry["item"]
                bonus = 2.5 * len(set(item.get("tags") or []) & set(config["primary_tags"])) + (4 if item["id"] in preferred else 0)
                scored.append((-(entry["score"] + bonus), profile[section].index(item)))
            return [profile[section][position] for _, position in sorted(scored)[:limit]]

        if experience_ids is not None:
            experiences = by_id(profile["experiences"], experience_ids)
        else:
            experiences = by_id(profile["experiences"], plan.get("experiences", [])) or best("experiences", config["preferred_experiences"], DEFAULT_EXPERIENCES)
            experiences.sort(key=profile["experiences"].index)  # keep the vault's date order
        if project_ids is not None:
            projects = by_id(profile["projects"], project_ids)
        else:
            projects = by_id(profile["projects"], plan.get("projects", [])) or best("projects", config["preferred_projects"], DEFAULT_PROJECTS)

        def groups(kind: str, wanted: Optional[List[str]], planned: List[str], usual: List[str], limit: int) -> List[Dict[str, Any]]:
            available = {k: [text.plain(v) for v in values if text.plain(v)] for k, values in profile[kind].items()}
            available = {k: v for k, v in available.items() if v}
            if wanted is None:
                wanted = [k for k in planned if k in available]
                if not wanted:
                    ranked = matching.rank(query, [{"key": k} for k in available], keywords, lambda e: f"{planner.label(e['key'])} {' , '.join(available[e['key']])}")
                    order = [e["item"]["key"] for e in ranked]
                    wanted = sorted(order, key=lambda k: k not in usual)[:limit]
            return [
                {"key": k, "category": planner.label(k),
                 "entries": ", ".join(sorted(available[k], key=lambda v: not any(text.contains_term(kw, v) for kw in job_keywords)))}
                for k in dict.fromkeys(wanted) if k in available
            ]

        def shape(item: Dict[str, Any], fields: List[str], position: int) -> Dict[str, Any]:
            options = vault.tiers_for(item)
            tier = str(tiers.get(item["id"]) or plan.get("points", {}).get(item["id"]) or item.get("selected_tier") or ("3" if position == 0 else "2"))
            tier = tier if tier in options else "2"
            custom = (bullets or {}).get(item["id"]) or plan.get("bullets", {}).get(item["id"])
            if custom:
                tier = tier if item["id"] in tiers else str(min(3, len(custom)))
                shown, available = custom[:int(tier)], len(custom[:3])
            else:
                shown, available = options[tier], len(options["3"])
            return {"id": item["id"], **{f: item.get(f, "") for f in fields}, "selected_tier": tier,
                    "available": available, "custom": custom or None, "bullets": shown}

        def extras(section: str) -> List[Dict[str, Any]]:
            return [entry["item"] for entry in matching.rank(query, profile[section], keywords)[:DEFAULT_EXTRAS]]

        return {
            "category": chosen,
            "company": company,
            "role": role,
            "reasoning": plan.get("reasoning", ""),
            "used_ai": bool(plan),
            "notes": notes,
            "keywords": job_keywords,
            "target_title": ", ".join(filter(None, [role, company])),
            "personal_info": profile["personal_info"],
            "education": profile["education"],
            "coursework": groups("coursework", coursework_groups, plan.get("coursework", []), config["coursework_keys"], DEFAULT_COURSE_ROWS),
            "skills": groups("skills", skill_groups, plan.get("skills", []), config["skill_categories"], DEFAULT_SKILL_ROWS),
            "experiences": [shape(e, ["role", "company", "duration", "location"], i) for i, e in enumerate(experiences)],
            "projects": [shape(p, ["title", "context"], i) for i, p in enumerate(projects)],
            "patents_certifications": extras("patents_certifications"),
            "pors_achievements": extras("pors_achievements"),
            "awards_medals": extras("awards_medals"),
        }

    def auto_fit(self, resume: Dict[str, Any], paper: str = "a4") -> Dict[str, Any]:
        """Make the resume fit one page. Returns {"resume", "changes"}."""
        index = {item["id"]: item for section in ("experiences", "projects") for item in self.pm.get_all()[section]}
        for section in ("experiences", "projects"):
            for item in resume.get(section) or []:
                if item.get("custom"):
                    item["_tiers"] = {str(n): item["custom"][:n] for n in (1, 2, 3)}
                elif item.get("id") in index:
                    item["_tiers"] = vault.tiers_for(index[item["id"]])
        fitted, _, changes = planner.fit_one_page(resume, paper)
        return {"resume": fitted, "changes": changes}

    def rank_projects(self, query: str) -> List[Dict[str, Any]]:
        """Every project with how well it matches a free-text query."""
        ranked = matching.rank(query, self.pm.get_all()["projects"], matching.extract_keywords(query))
        return [{"id": r["item"]["id"], "score": r["score"], "matched": r["matched"]} for r in ranked]
