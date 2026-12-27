"""The jstMyRB web app: API and static files. Start it with `python run.py`."""
import base64
import binascii
import json
import mimetypes
import os
import re
import time
import uuid
from typing import Any, Dict, List, Literal, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent import resume_import
from agent.ats_scorer import ats_scorer
from agent.bullet_critic import bullet_critic
from agent.categories import CATEGORY_CONFIGS
from agent.cover_letter_agent import CoverLetterAgent
from agent.db import db
from agent.github_tracker import GitHubError, GitHubTracker
from agent.jd_parser import jd_parser
from agent.llm_router import OLLAMA_ENDPOINT, PROVIDERS, estimate_cost, load_settings, router, save_settings
from agent.portfolio_export import is_template_bullet
from agent.profile_manager import GROUPS, SECTIONS, ProfileManager
from agent.renderer import ResumeRenderer
from agent.skill_core import document, exports, text, vault
from agent.strategist import strategist
from agent.tailor_agent import TailorAgent, fit_info
from agent.tracker import STAGES, tracker
from path_utils import get_bundle_dir
from portfolio_routes import create_portfolio_router

STATIC_DIR = os.path.join(get_bundle_dir(), "static")

app = FastAPI(title="jstMyRB", version="3.1")
pm = ProfileManager()
tailor_agent = TailorAgent(pm, strategist)
renderer = ResumeRenderer()
github = GitHubTracker(strategist)
letters = CoverLetterAgent(pm)

mimetypes.add_type("text/javascript", ".js")  # some Windows set-ups report another type, which browsers refuse
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(create_portfolio_router(pm, load_settings, save_settings))


@app.exception_handler(vault.VaultError)
@app.exception_handler(ValueError)
@app.exception_handler(GitHubError)
def show_message(_: Request, error: Exception) -> JSONResponse:
    """Problems the person can fix, as a plain message."""
    return JSONResponse(status_code=400, content={"detail": str(error)})


Paper = Literal["a4", "letter"]
FontSize = Optional[float]


class TailorRequest(BaseModel):
    category: str = "auto"
    company: str = ""
    role: str = ""
    job_text: str = ""
    tiers: Dict[str, str] = {}
    project_ids: Optional[List[str]] = None
    experience_ids: Optional[List[str]] = None
    skill_groups: Optional[List[str]] = None
    coursework_groups: Optional[List[str]] = None
    bullets: Dict[str, List[str]] = {}
    skill_entries: Dict[str, List[str]] = {}
    entry_ids: Dict[str, List[str]] = {}
    summary: Optional[str] = None
    headline: Optional[str] = None
    style: Dict[str, Any] = {}
    use_ai: bool = False
    auto_fit: bool = False
    font_size: FontSize = Field(None, ge=8, le=12)
    line_height: Optional[float] = Field(None, ge=1, le=1.6)
    paper: Paper = "a4"


class RenderRequest(BaseModel):
    resume: Dict[str, Any]
    font_size: FontSize = Field(None, ge=8, le=12)
    line_height: Optional[float] = Field(None, ge=1, le=1.6)
    paper: Paper = "a4"


class GroupRequest(BaseModel):
    name: str
    entries: List[str]
    old_name: str = ""


class BulletRequest(BaseModel):
    old: str
    new: str


class SettingsRequest(BaseModel):
    llm_provider: Optional[str] = None
    gemini_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    ollama_endpoint: Optional[str] = None
    model: Optional[str] = None
    clear: List[str] = []


class JobRequest(BaseModel):
    job_text: str
    company: str = ""
    role: str = ""


class CritiqueRequest(BaseModel):
    bullet: str
    role: str = ""


class ApplicationRequest(BaseModel):
    company: str
    role: str
    stage: str = ""
    job_text: str = ""
    cover_letter: str = ""
    notes: str = ""
    next_action_date: str = ""
    job_url: str = ""
    resume: Optional[Dict[str, Any]] = None


class ApplicationChanges(BaseModel):
    company: Optional[str] = None
    role: Optional[str] = None
    stage: Optional[str] = None
    notes: Optional[str] = None
    next_action_date: Optional[str] = None
    job_url: Optional[str] = None


class LetterRequest(BaseModel):
    company: str
    role: str
    job_text: str = ""
    use_ai: bool = True


class SummaryRequest(BaseModel):
    company: str = ""
    role: str = ""
    job_text: str = ""


class SavedResumeRequest(BaseModel):
    name: str
    state: Dict[str, Any]
    summary: Dict[str, Any] = {}


class RenameRequest(BaseModel):
    name: str


class ReadResumeRequest(BaseModel):
    text: str = ""
    filename: str = ""
    data_base64: str = ""


class ApplyImportRequest(BaseModel):
    import_id: str
    keys: List[str]


class GitHubImportRequest(BaseModel):
    username: str = ""
    repo: str


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "index.html"), headers={"Cache-Control": "no-cache"})


@app.get("/api/status")
def status() -> Dict[str, Any]:
    return {
        "ai_provider": router.resolve_provider(),
        "is_sample": pm.is_sample(),
        "invented_bullets": [item["id"] for section in ("experiences", "projects") for item in pm.get_all()[section] if any(map(is_template_bullet, item["bullets"]))],
        "stages": STAGES,
        "categories": [{"key": key, "title": config["title"]} for key, config in CATEGORY_CONFIGS.items()],
        "templates": [{"key": key, **look} for key, look in document.TEMPLATES.items()],
    }


# -- vault ------------------------------------------------------------------
@app.get("/api/profile")
def get_profile() -> Dict[str, Any]:
    return pm.get_all()


@app.get("/api/profile/export")
def export_profile() -> JSONResponse:
    return JSONResponse(pm.get_all(), headers={"Content-Disposition": "attachment; filename=career_vault.json"})


@app.post("/api/profile/import")
def import_profile(data: Dict[str, Any]) -> Dict[str, Any]:
    pm.import_profile(data)
    db.restore_work(data)
    return pm.get_all()


@app.get("/api/backup")
def backup(download: bool = False) -> JSONResponse:
    """Everything the person has made: vault, applications and saved resumes. AI keys are not included."""
    headers = {"Content-Disposition": 'attachment; filename="jstmyrb-backup.json"'} if download else {}
    return JSONResponse({"format": "jstmyrb-backup", "vault": pm.get_all(), **db.export_work()}, headers=headers)


@app.post("/api/profile/reset")
def reset_profile() -> Dict[str, Any]:
    pm.start_blank()
    return pm.get_all()


@app.get("/api/profile/versions")
def profile_versions() -> List[Dict[str, Any]]:
    return db.get_versions()


@app.post("/api/profile/versions/{version_id}/restore")
def restore_version(version_id: int) -> Dict[str, Any]:
    if not pm.restore(version_id):
        raise HTTPException(404, "That version no longer exists.")
    return pm.get_all()


@app.put("/api/profile/personal_info")
def update_personal_info(info: Dict[str, Any]) -> Dict[str, Any]:
    return pm.update_personal_info(info)


def _known(value: str, allowed: Any) -> str:
    if value not in allowed:
        raise HTTPException(404, "There is no such section.")
    return value


@app.put("/api/profile/groups/{kind}")
def save_group(kind: str, req: GroupRequest) -> Dict[str, Any]:
    pm.save_group(_known(kind, GROUPS), req.name, req.entries, req.old_name)
    return pm.get_all()[kind]


@app.delete("/api/profile/groups/{kind}")
def delete_group(kind: str, name: str) -> Dict[str, Any]:
    if not pm.delete_group(_known(kind, GROUPS), name):
        raise HTTPException(404, "That group no longer exists.")
    return pm.get_all()[kind]


@app.post("/api/profile/items/{section}")
def add_item(section: str, values: Dict[str, Any]) -> Dict[str, Any]:
    return pm.add_item(_known(section, SECTIONS), values)


@app.put("/api/profile/items/{section}/{item_id}")
def update_item(section: str, item_id: str, values: Dict[str, Any]) -> Dict[str, Any]:
    item = pm.update_item(_known(section, SECTIONS), item_id, values)
    if item is None:
        raise HTTPException(404, "That entry no longer exists.")
    return item


@app.put("/api/profile/items/{section}/{item_id}/bullet")
def replace_bullet(section: str, item_id: str, req: BulletRequest) -> Dict[str, Any]:
    item = pm.replace_bullet(_known(section, ("experiences", "projects")), item_id, req.old, req.new)
    if item is None:
        raise HTTPException(404, "That bullet is no longer in your vault.")
    return item


@app.delete("/api/profile/items/{section}/{item_id}")
def delete_item(section: str, item_id: str) -> Dict[str, bool]:
    if not pm.delete_item(_known(section, SECTIONS), item_id):
        raise HTTPException(404, "That entry no longer exists.")
    return {"ok": True}


# -- resume -------------------------------------------------------------------
@app.post("/api/resume/tailor")
def tailor_resume(req: TailorRequest) -> Dict[str, Any]:
    resume = tailor_agent.tailor_resume(
        req.category, req.company, req.role, req.job_text, req.tiers, req.project_ids, req.experience_ids,
        req.skill_groups, req.coursework_groups, req.bullets, req.use_ai,
        req.skill_entries, req.entry_ids, req.summary, req.headline, req.style)
    changes: List[str] = []
    if req.auto_fit:
        fitted = tailor_agent.auto_fit(resume, req.paper)
        resume, changes = fitted["resume"], fitted["changes"]
    page = renderer.page(resume, req.font_size, req.line_height, req.paper)
    return {
        "resume": resume,
        "sections": [{k: s[k] for k in ("key", "title", "usual", "hidden")} for s in document.arranged(resume)],
        "html": renderer.render_html(resume, page, req.paper, toolbar=False),
        "fit": fit_info(page),
        "score": ats_scorer.score_resume(resume, resume["keywords"]),
        "changes": changes,
        "ai_error": router.last_error if req.use_ai and not resume["used_ai"] else "",
    }


def _file_name(resume: Dict[str, Any], extension: str) -> str:
    parts = [(resume.get("personal_info") or {}).get("name"), resume.get("company"), resume.get("role") or "Resume"]
    name = "_".join(filter(None, (re.sub(r"[^A-Za-z0-9]+", "_", text.plain(p)).strip("_") for p in parts)))
    return f"{name[:100] or 'Resume'}.{extension}"


@app.post("/api/resume/{kind}")
def download_resume(kind: Literal["pdf", "html", "tex", "docx", "txt", "md", "json"], req: RenderRequest) -> Response:
    page = renderer.page(req.resume, req.font_size, req.line_height, req.paper)
    if kind == "pdf":
        if page.fill > 1:
            raise HTTPException(409, f"The resume is {page.fill - 1:.0%} longer than {'two pages' if page.max_pages > 1 else 'one page'}. Use Fit to page, or remove something.")
        body, media = renderer.render_pdf(req.resume, page), "application/pdf"
    elif kind == "html":
        body, media = renderer.render_html(req.resume, page, req.paper).encode("utf-8"), "text/html; charset=utf-8"
    elif kind == "docx":
        body, media = renderer.render_docx(req.resume, page, req.paper), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif kind == "txt":
        body, media = exports.to_text(req.resume).encode("utf-8"), "text/plain; charset=utf-8"
    elif kind == "md":
        body, media = exports.to_markdown(req.resume).encode("utf-8"), "text/markdown; charset=utf-8"
    elif kind == "json":
        body, media = json.dumps(exports.to_json_resume(req.resume), indent=2, ensure_ascii=False).encode("utf-8"), "application/json"
    else:
        body, media = renderer.render_latex(req.resume, page.font_size, req.paper, page.line_height).encode("utf-8"), "application/x-tex"
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{_file_name(req.resume, kind)}"'})


@app.post("/api/resume_summary")
def write_summary(req: SummaryRequest) -> Dict[str, str]:
    return strategist.summary(req.role, req.company, req.job_text, pm.get_all())


# -- saved resumes ---------------------------------------------------------------
def _resume_name(name: str) -> str:
    name = text.plain(name)[:120]
    if not name:
        raise ValueError("Give the resume a name.")
    return name


def _saved_resume(resume_id: str) -> Dict[str, Any]:
    saved = db.get_resume(resume_id)
    if not saved:
        raise HTTPException(404, "That saved resume no longer exists.")
    return saved


@app.get("/api/resumes")
def saved_resumes() -> List[Dict[str, Any]]:
    return db.get_resumes()


@app.get("/api/resumes/{resume_id}")
def saved_resume(resume_id: str) -> Dict[str, Any]:
    return _saved_resume(resume_id)


@app.post("/api/resumes")
def save_resume(req: SavedResumeRequest) -> Dict[str, Any]:
    return {"id": db.save_resume(_resume_name(req.name), req.state, req.summary), "resumes": db.get_resumes()}


@app.put("/api/resumes/{resume_id}")
def update_resume(resume_id: str, req: SavedResumeRequest) -> Dict[str, Any]:
    _saved_resume(resume_id)
    return {"id": db.save_resume(_resume_name(req.name), req.state, req.summary, resume_id), "resumes": db.get_resumes()}


@app.patch("/api/resumes/{resume_id}")
def rename_resume(resume_id: str, req: RenameRequest) -> Dict[str, Any]:
    saved = _saved_resume(resume_id)
    return {"id": db.save_resume(_resume_name(req.name), saved["state"], saved["summary"], resume_id), "resumes": db.get_resumes()}


@app.post("/api/resumes/{resume_id}/copy")
def copy_resume(resume_id: str) -> Dict[str, Any]:
    saved = _saved_resume(resume_id)
    return {"id": db.save_resume(_resume_name(f"{saved['name']} (copy)"), saved["state"], saved["summary"]), "resumes": db.get_resumes()}


@app.delete("/api/resumes/{resume_id}")
def delete_resume(resume_id: str) -> Dict[str, Any]:
    if not db.delete_resume(resume_id):
        raise HTTPException(404, "That saved resume no longer exists.")
    return {"resumes": db.get_resumes()}


@app.get("/api/projects/rank")
def rank_projects(q: str = "") -> List[Dict[str, Any]]:
    return tailor_agent.rank_projects(q)


@app.post("/api/job/analyse")
def analyse_job(req: JobRequest) -> Dict[str, Any]:
    parsed = jd_parser.parse_job_description(req.job_text, req.company, req.role)
    return {**parsed, **jd_parser.compute_gap_analysis(parsed, pm.get_all())}


@app.post("/api/bullet/critique")
def critique_bullet(req: CritiqueRequest) -> Dict[str, Any]:
    return bullet_critic.critique_bullet(req.bullet)


@app.post("/api/bullet/improve")
def improve_bullet(req: CritiqueRequest) -> Dict[str, Any]:
    return bullet_critic.ai_improve_bullet(req.bullet, req.role)


# -- cover letter ----------------------------------------------------------------
@app.post("/api/cover_letter")
def cover_letter(req: LetterRequest) -> Dict[str, Any]:
    return letters.generate(req.company, req.role, req.job_text, req.use_ai)


# -- application board -------------------------------------------------------------
def _board() -> Dict[str, Any]:
    return {"board": tracker.get_board(), "metrics": tracker.get_metrics()}


@app.get("/api/tracker")
def get_board() -> Dict[str, Any]:
    return _board()


@app.post("/api/tracker")
def save_application(req: ApplicationRequest) -> Dict[str, Any]:
    saved = tracker.save(req.company, req.role, req.stage, req.job_text, req.resume, req.cover_letter, req.notes, req.next_action_date, req.job_url)
    return {**saved, **_board()}


@app.patch("/api/tracker/{app_id}")
def change_application(app_id: str, req: ApplicationChanges) -> Dict[str, Any]:
    if not tracker.update(app_id, req.model_dump(exclude_none=True)):
        raise HTTPException(404, "That application no longer exists.")
    return _board()


@app.delete("/api/tracker/{app_id}")
def delete_application(app_id: str) -> Dict[str, Any]:
    if not tracker.delete(app_id):
        raise HTTPException(404, "That application no longer exists.")
    return _board()


@app.get("/api/tracker/{app_id}/{document}", response_class=HTMLResponse)
def saved_document(app_id: str, document: Literal["resume", "cover_letter"]) -> HTMLResponse:
    """The resume or letter exactly as it was when it was saved."""
    if document == "resume":
        resume = tracker.saved_resume(app_id)
        if resume:
            return HTMLResponse(renderer.render_html(resume, renderer.page(resume)))
    else:
        letter = (db.get_application(app_id) or {}).get("cover_letter_text")
        if letter:
            return HTMLResponse(letter, headers={"Content-Security-Policy": "script-src 'none'"})
    raise HTTPException(404, "Nothing was saved for this application.")


# -- imports ------------------------------------------------------------------------
_imports: Dict[str, Dict[str, Any]] = {}  # entries found in a document, waiting for the person's choice
IMPORT_MINUTES = 60


@app.post("/api/import/read")
def read_resume(req: ReadResumeRequest) -> Dict[str, Any]:
    """Find entries in pasted text or an uploaded PDF, Word or text file. Nothing is saved yet."""
    source = req.text
    if req.data_base64:
        try:
            source = resume_import.file_text(req.filename, base64.b64decode(req.data_base64, validate=True))
        except binascii.Error:
            raise ValueError("The upload could not be read.") from None
    # A sample person is removed before the import, so their entries must not count as already known.
    known = vault.ensure_shape({}) if pm.is_sample() else pm.get_all()
    items = resume_import.preview(resume_import.parse(source[:200_000]), known)
    for key in [k for k, v in _imports.items() if time.time() - v["created"] > IMPORT_MINUTES * 60]:
        _imports.pop(key, None)
    import_id = uuid.uuid4().hex
    _imports[import_id] = {"items": items, "created": time.time()}
    return {"import_id": import_id, "items": [{k: v for k, v in item.items() if k != "incoming"} for item in items]}


@app.post("/api/import/apply")
def apply_import(req: ApplyImportRequest) -> Dict[str, int]:
    waiting = _imports.pop(req.import_id, None)
    if not waiting:
        raise HTTPException(410, "This preview has expired. Read the resume again.")
    if pm.is_sample() and req.keys:
        pm.start_blank()
    return {"added": resume_import.apply(pm, waiting["items"], req.keys)}


@app.get("/api/github/repos")
def github_repos(username: str = "") -> Dict[str, Any]:
    repos = github.fetch_repos(username or pm.get_all()["personal_info"].get("github", ""))
    known = {str(p.get("github_url", "")).lower().rstrip("/") for p in pm.get_all()["projects"]}
    known_names = {text.slug(p.get("title")) for p in pm.get_all()["projects"]}
    for repo in repos:
        repo["imported"] = repo["url"].lower() in known or text.slug(repo["name"]) in known_names
    return {"repos": repos}


@app.post("/api/github/import")
def github_import(req: GitHubImportRequest) -> Dict[str, Any]:
    repo = github.fetch_repo(req.username or pm.get_all()["personal_info"].get("github", ""), req.repo)
    return pm.add_item("projects", github.project_from_repo(repo))


# -- settings --------------------------------------------------------------------------
@app.get("/api/settings")
def get_settings() -> Dict[str, Any]:
    """AI settings. Keys are never sent back, only whether one is set."""
    saved = load_settings()
    provider = saved.get("llm_provider", "auto")
    return {
        "llm_provider": provider,
        "active": router.resolve_provider(),
        "has_key": {p: bool(router.get_api_key(p)) for p in PROVIDERS if p != "ollama"},
        "ollama_endpoint": saved.get("ollama_endpoint") or OLLAMA_ENDPOINT,
        "model": saved.get(f"{provider}_model", "") if provider in PROVIDERS else "",
        "usage": [{**row, "cost_usd": estimate_cost(row["provider"], row["model"], row["tokens_in"], row["tokens_out"])} for row in db.get_api_usage()],
    }


@app.post("/api/settings")
def update_settings(req: SettingsRequest) -> Dict[str, Any]:
    saved = load_settings()
    if req.llm_provider is not None:
        if req.llm_provider not in ("auto", *PROVIDERS):
            raise ValueError("Unknown AI provider.")
        saved["llm_provider"] = req.llm_provider
    for provider in PROVIDERS[:-1]:
        key = (getattr(req, f"{provider}_api_key") or "").strip()
        if key:
            saved[f"{provider}_api_key"] = key
        elif provider in req.clear:
            saved.pop(f"{provider}_api_key", None)
    if req.ollama_endpoint is not None:
        endpoint = req.ollama_endpoint.strip()
        if endpoint and not re.match(r"https?://", endpoint):
            raise ValueError("The Ollama address must start with http:// or https://.")
        saved["ollama_endpoint"] = endpoint
    if req.model is not None and saved.get("llm_provider") in PROVIDERS:
        saved[f"{saved['llm_provider']}_model"] = req.model.strip()
    save_settings(saved)
    return get_settings()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
