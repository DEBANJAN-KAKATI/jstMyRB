#!/usr/bin/env python3
"""jstMyRB: tailor a resume from a local career vault.

Commands
  init      create a career vault file to fill in
  import    create a vault from a JSON Resume file
  validate  check the vault for missing or placeholder data
  rank      show which vault entries suit a job
  build     write a one- or two-page resume (PDF, HTML and JSON; Word, text, Markdown and JSON Resume on request)
  score     score a built resume against a job
  critique  check bullets against the XYZ pattern

Needs Python 3.8 or newer and nothing else. Works offline on local files only.
"""
import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from jstmyrb_core import __version__, ats, critic, exports, matching, planner, webpage  # noqa: E402
from jstmyrb_core.document import TEMPLATES  # noqa: E402
from jstmyrb_core.text import plain  # noqa: E402
from jstmyrb_core.vault import VaultError, ensure_shape, load_json, save_json, tiers_for, validate  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_VAULT = "career_vault.json"
EXTENSIONS = {"jsonresume": "jsonresume.json"}


def read_text(path: str) -> str:
    if not path:
        return ""
    if path == "-":
        return sys.stdin.read()
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as error:
        raise VaultError(f"Could not read {path}: {error}") from None


def emit(args: argparse.Namespace, data: Dict[str, Any], lines: List[str]) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else "\n".join(lines))


def load_vault(args: argparse.Namespace) -> Dict[str, Any]:
    if not os.path.exists(args.vault):
        raise VaultError(f"No vault at {args.vault}. Create one with: jstmyrb.py init --vault {args.vault}")
    return load_json(args.vault)


def color(value: str) -> str:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise argparse.ArgumentTypeError("use a color such as #1746d1")
    return value


def cmd_import(args: argparse.Namespace) -> int:
    data = load_json(args.file)
    if not exports.is_json_resume(data):
        raise VaultError(f"{args.file} is not a JSON Resume file (it has no \"basics\" section).")
    if os.path.exists(args.vault):
        raise VaultError(f"{args.vault} already exists and was left unchanged.")
    vault = ensure_shape(exports.from_json_resume(data))
    save_json(args.vault, vault)
    emit(args, {"created": args.vault}, [f"Created {args.vault} from {args.file}. Run validate next."])
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    if os.path.exists(args.vault):
        raise VaultError(f"{args.vault} already exists and was left unchanged.")
    source = os.path.join(ROOT, "examples", "sample-vault.json") if args.sample else os.path.join(ROOT, "assets", "vault.template.json")
    save_json(args.vault, load_json(source))
    kind = "a sample vault for a fictional person" if args.sample else "an empty vault template"
    emit(args, {"created": args.vault, "sample": args.sample}, [f"Created {kind}: {args.vault}"])
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    errors, warnings = validate(load_vault(args))
    lines = [f"ERROR    {e}" for e in errors] + [f"WARNING  {w}" for w in warnings]
    lines.append(f"{len(errors)} error(s), {len(warnings)} warning(s)." if lines else "The vault is ready.")
    emit(args, {"ok": not errors, "errors": errors, "warnings": warnings}, lines)
    return 1 if errors else 0


def cmd_rank(args: argparse.Namespace) -> int:
    vault, job = ensure_shape(load_vault(args)), read_text(args.jd)
    if not job and not args.role:
        raise VaultError("Give a job description (--jd FILE) or a role (--role TITLE).")
    result = planner.tailor(vault, job, args.role, args.company)
    data: Dict[str, Any] = {"keywords": result["keywords"]}
    lines = ["Job keywords: " + (", ".join(result["keywords"]) or "none found")]
    everything = " . ".join([ats.resume_text({**vault, "coursework": vault["coursework"]}), *(matching.item_text(i) for s in ("experiences", "projects") for i in vault[s])])
    data["not_in_vault"] = [k for k in result["keywords"] if not matching.contains_term(k, everything)]
    if data["not_in_vault"]:
        lines.append("Not in your vault: " + ", ".join(data["not_in_vault"]))
    for section in ("experiences", "projects"):
        data[section] = []
        lines += ["", section.capitalize()]
        for entry in result["ranking"][section]:
            item = entry["item"]
            name = plain(item.get("title") or f"{item.get('role', '')} at {item.get('company', '')}")
            data[section].append({"id": item["id"], "name": name, "score": entry["score"], "matched": entry["matched"]})
            lines.append(f"  {entry['score']:7.2f}  {item['id']}  {name}" + (f"  [{', '.join(entry['matched'])}]" if entry["matched"] else ""))
    emit(args, data, lines)
    return 0


def file_stem(resume: Dict[str, Any]) -> str:
    words = [plain(resume["personal_info"].get("name")), plain(resume.get("company")) or plain(resume.get("role")), "Resume"]
    return re.sub(r"_+", "_", re.sub(r"[^\w-]+", "_", "_".join(w for w in words if w))).strip("_") or "Resume"


def cmd_build(args: argparse.Namespace) -> int:
    raw = load_vault(args)
    errors, warnings = validate(raw)
    if errors:
        raise VaultError("Fix the vault first:\n  - " + "\n  - ".join(errors))
    plan = load_json(args.plan) if args.plan else {}
    if not isinstance(plan, dict):
        raise VaultError("The plan must be a JSON object.")
    chosen = {"template": args.template, "accent": args.accent, "pages": args.pages}
    if any(chosen.values()):
        base = plan.get("style") if isinstance(plan.get("style"), dict) else {}
        plan = {**plan, "style": {**base, **{k: v for k, v in chosen.items() if v}}}
    formats = list(dict.fromkeys(["pdf", "html", *args.format]))
    result = planner.tailor(raw, read_text(args.jd), args.role, args.company, plan)
    resume, page, changes = planner.fit_one_page(result["resume"], args.paper, result["pinned"], allow_trim=not args.no_trim)
    if page.fill > 1:
        raise VaultError(
            f"The content is {page.fill - 1:.0%} longer than {'two pages' if page.max_pages > 1 else 'one page'} even at {page.font_size:g}pt. "
            "Select fewer entries, lower their tiers or shorten bullets in the plan."
        )
    if page.unsupported:
        warnings.append(f"The PDF font cannot show these characters, so they were left out: {' '.join(sorted(page.unsupported))}. The HTML version has them.")

    score = ats.score(resume, result["keywords"])
    resume["keywords"] = result["keywords"]
    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, args.name or file_stem(resume))
    files = {kind: f"{stem}.{EXTENSIONS.get(kind, kind)}" for kind in (*formats, "json")}
    with open(files["pdf"], "wb") as handle:
        handle.write(page.to_pdf(title=f"{plain(resume['personal_info'].get('name'))} - Resume", author=plain(resume["personal_info"].get("name"))))
    with open(files["html"], "w", encoding="utf-8") as handle:
        handle.write(webpage.render(resume, page.font_size, page.line_height, args.paper))
    if "docx" in files:
        with open(files["docx"], "wb") as handle:
            handle.write(exports.to_docx(resume, page.font_size, page.line_height, args.paper))
    for kind, convert in (("txt", exports.to_text), ("md", exports.to_markdown)):
        if kind in files:
            with open(files[kind], "w", encoding="utf-8") as handle:
                handle.write(convert(resume))
    if "jsonresume" in files:
        save_json(files["jsonresume"], exports.to_json_resume(resume))
    save_json(files["json"], resume)

    data = {
        "files": files, "pages": page.page_count, "template": page.style["template"], "page_fill_percent": round(page.fill * 100), "font_size": page.font_size, "changes": changes, "score": score, "warnings": warnings,
        "used": {s: [{"id": i["id"], "bullets": len(i["bullets"])} for i in resume[s]] for s in ("experiences", "projects")},
    }
    names = {"json": "Data", "docx": "Word", "txt": "Text", "md": "Markdown", "jsonresume": "JSON Resume"}
    lines = [*(f"{names.get(kind, kind.upper()):<12} {path}" for kind, path in files.items()), "",
             f"{'Two pages' if page.page_count > 1 else 'One page'}, {data['page_fill_percent']}% full, {page.font_size:g}pt type.", f"Score {score['total_score']}/100 ({score['status']})."]
    if page.fill < 0.8:
        lines.append("The page has room for more: add entries or bullets to the vault.")
    for heading, entries in (("Cut to fit", changes), ("Suggestions", score["suggestions"]), ("Warnings", warnings)):
        if entries:
            lines += ["", heading, *(f"  - {e}" for e in entries)]
    emit(args, data, lines)
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    resume = load_json(args.resume)
    if not isinstance(resume, dict) or not isinstance(resume.get("personal_info"), dict):
        raise VaultError(f"{args.resume} is not a resume written by the build command.")
    job = read_text(args.jd)
    result = ats.score(resume, matching.extract_keywords(job) if job else resume.get("keywords"))
    lines = [f"Score {result['total_score']}/100 ({result['grade']}, {result['status']})"]
    for key, points in result["breakdown"].items():
        shown = "not scored, no job given" if points is None else f"{points}/{result['max'][key]}"
        lines.append(f"  {key.replace('_', ' '):<13} {shown}")
    lines += [f"  - {s}" for s in result["suggestions"]]
    emit(args, result, lines)
    return 0


def cmd_critique(args: argparse.Namespace) -> int:
    if args.bullet:
        entries = [("", b) for b in args.bullet]
    else:
        vault = ensure_shape(load_vault(args))
        entries = [(item["id"], b) for s in ("experiences", "projects") for item in vault[s] for b in tiers_for(item)["3"]]
    results = [{"id": item_id, **critic.critique(bullet)} for item_id, bullet in entries]
    lines = []
    for r in sorted(results, key=lambda r: r["score"]) if not args.bullet else results:
        lines.append(f"{r['score']:3d}  {r['id'] + ': ' if r['id'] else ''}{plain(r['bullet'])}")
        lines += [f"       - {issue}" for issue in r["issues"]]
    emit(args, {"bullets": results}, lines or ["No bullets found."])
    return 0


def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print machine-readable JSON")
    vault = argparse.ArgumentParser(add_help=False)
    vault.add_argument("--vault", default=DEFAULT_VAULT, help=f"career vault file (default: {DEFAULT_VAULT})")
    job = argparse.ArgumentParser(add_help=False)
    job.add_argument("--jd", default="", help="text file with the job description, or - for standard input")
    job.add_argument("--role", default="", help="job title")
    job.add_argument("--company", default="", help="company name")

    top = argparse.ArgumentParser(prog="jstmyrb.py", description="Tailor a resume from a local career vault.")
    top.add_argument("--version", action="version", version=f"jstMyRB {__version__}")
    commands = top.add_subparsers(dest="command", required=True)
    p = commands.add_parser("init", parents=[common, vault], help="create a career vault")
    p.add_argument("--sample", action="store_true", help="fill it with a fictional person, to try the tool")
    p.set_defaults(run=cmd_init)
    p = commands.add_parser("import", parents=[common, vault], help="create a vault from a JSON Resume file")
    p.add_argument("file", help="JSON Resume file (jsonresume.org)")
    p.set_defaults(run=cmd_import)
    commands.add_parser("validate", parents=[common, vault], help="check the vault").set_defaults(run=cmd_validate)
    commands.add_parser("rank", parents=[common, vault, job], help="rank vault entries for a job").set_defaults(run=cmd_rank)
    p = commands.add_parser("build", parents=[common, vault, job], help="write a resume that fits its page")
    p.add_argument("--plan", default="", help="JSON file with your selection and rewritten bullets")
    p.add_argument("--out", default="resume-output", help="output folder (default: resume-output)")
    p.add_argument("--name", default="", type=lambda v: re.sub(r"[^\w-]+", "_", v).strip("_"), help="file name without extension")
    p.add_argument("--paper", choices=("a4", "letter"), default="a4")
    p.add_argument("--template", choices=tuple(TEMPLATES), default="", help="look of the resume (default: classic)")
    p.add_argument("--accent", type=color, metavar="#RRGGBB", help="accent color")
    p.add_argument("--pages", choices=("1", "2"), default="", help="most pages allowed (default: 1)")
    p.add_argument("--format", action="append", default=[], choices=("docx", "txt", "md", "jsonresume"), help="also write this format; repeat for several")
    p.add_argument("--no-trim", action="store_true", help="stop instead of cutting content when it does not fit")
    p.set_defaults(run=cmd_build)
    p = commands.add_parser("score", parents=[common], help="score a built resume")
    p.add_argument("resume", help="the .json file written by build")
    p.add_argument("--jd", default="", help="text file with the job description (default: the job it was built for)")
    p.set_defaults(run=cmd_score)
    p = commands.add_parser("critique", parents=[common, vault], help="check bullets against the XYZ pattern")
    p.add_argument("--bullet", action="append", help="bullet to check; repeat for several (default: the whole vault)")
    p.set_defaults(run=cmd_critique)
    return top


def main(argv: List[str] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except VaultError as error:
        if args.json:
            print(json.dumps({"error": str(error)}, ensure_ascii=False))
        else:
            print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
