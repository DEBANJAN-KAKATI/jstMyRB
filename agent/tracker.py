"""Job application board."""
import json
from typing import Any, Dict, List, Optional

from agent.db import db
from agent.skill_core import ats, layout, matching, text

STAGES = ["Wishlist", "Applied", "Online Assessment", "Interview", "Offer", "Rejected"]
_PROGRESS = {stage: position for position, stage in enumerate(STAGES[:-1])}


def _further(old: Optional[str], new: str) -> str:
    """The furthest stage reached. Rejection does not undo progress."""
    return new if _PROGRESS.get(new, -1) > _PROGRESS.get(old or "", -1) else old or "Applied"


class ApplicationTracker:
    @staticmethod
    def _card(app: Dict[str, Any]) -> Dict[str, Any]:
        """What the board needs, without the large saved documents."""
        return {
            **{k: app.get(k) or "" for k in ("id", "company", "role", "stage", "notes", "next_action_date", "job_url", "jd_snapshot", "created_at", "updated_at")},
            "ats_score": round(app["ats_score"]) if app.get("ats_score") else None,
            "has_resume": bool(app.get("resume_json")),
            "has_cover_letter": bool(app.get("cover_letter_text")),
        }

    @staticmethod
    def _link(value: str) -> str:
        """The posting's address, or an error if it is not a web address."""
        if text.plain(value) and not layout.safe_url(value):
            raise ValueError("The link to the job must be a web address.")
        return layout.safe_url(value)

    def get_board(self) -> Dict[str, List[Dict[str, Any]]]:
        board: Dict[str, List[Dict[str, Any]]] = {stage: [] for stage in STAGES}
        for app in db.get_applications():
            board[app["stage"] if app["stage"] in board else "Applied"].append(self._card(app))
        return board

    def save(self, company: str, role: str, stage: str = "", job_text: str = "", resume: Optional[Dict[str, Any]] = None,
             cover_letter: str = "", notes: str = "", next_action_date: str = "", job_url: str = "") -> Dict[str, Any]:
        """Add an application, or add to the existing card for the same company and role.

        Only what is given changes, and an existing card stays in its stage unless one is named.
        """
        company, role = text.plain(company), text.plain(role)
        if not company or not role:
            raise ValueError("Enter both a company and a role.")
        if stage and stage not in STAGES:
            raise ValueError(f'Unknown stage "{stage}".')
        existing = db.find_application(company, role)
        fields: Dict[str, Any] = {"jd_snapshot": job_text, "cover_letter_text": cover_letter, "notes": notes, "next_action_date": next_action_date, "job_url": self._link(job_url)}
        fields = {k: v for k, v in fields.items() if v}
        if stage or not existing:
            fields["stage"] = stage or "Applied"
            fields["furthest_stage"] = _further((existing or {}).get("furthest_stage") or (existing or {}).get("stage"), fields["stage"])
        if resume:
            job = job_text or (existing or {}).get("jd_snapshot") or ""
            fields["resume_json"] = json.dumps(resume, ensure_ascii=False)
            fields["ats_score"] = ats.score(resume, matching.extract_keywords(f"{role}. {job}") if job else None)["total_score"]
        if existing:
            app_id = db.save_application(fields, existing["id"])
        else:
            app_id = db.save_application({"company": company, "role": role, **fields})
        return {"id": app_id, "created": existing is None}

    def update(self, app_id: str, changes: Dict[str, Any]) -> bool:
        app = db.get_application(app_id)
        if not app:
            return False
        stage = changes.get("stage")
        if stage is not None:
            if stage not in STAGES:
                raise ValueError(f'Unknown stage "{stage}".')
            changes = {**changes, "furthest_stage": _further(app.get("furthest_stage") or app["stage"], stage)}
        for field in ("company", "role"):
            if field in changes and not text.plain(changes[field]):
                raise ValueError(f"The {field} cannot be empty.")
        if "job_url" in changes:
            changes = {**changes, "job_url": self._link(changes["job_url"])}
        db.save_application(changes, app_id)
        return True

    def saved_resume(self, app_id: str) -> Optional[Dict[str, Any]]:
        app = db.get_application(app_id)
        return json.loads(app["resume_json"]) if app and app.get("resume_json") else None

    def delete(self, app_id: str) -> bool:
        return db.delete_application(app_id)

    def get_metrics(self) -> Dict[str, Any]:
        """Counts of applications sent and how many reached an interview or an offer, whatever happened later."""
        applications = db.get_applications()
        reached = [_PROGRESS.get(a.get("furthest_stage") or a["stage"], 1) for a in applications if a["stage"] != "Wishlist"]
        interviews = sum(p >= _PROGRESS["Interview"] for p in reached)
        offers = sum(p >= _PROGRESS["Offer"] for p in reached)
        sent = len(reached)
        return {
            "total": len(applications), "sent": sent, "interviews": interviews, "offers": offers,
            "interview_rate": round(100 * interviews / sent) if sent else None,
            "offer_rate": round(100 * offers / sent) if sent else None,
        }


tracker = ApplicationTracker()
