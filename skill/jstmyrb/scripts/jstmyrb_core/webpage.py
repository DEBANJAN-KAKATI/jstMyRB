"""The HTML version: the same page with a small on-screen toolbar that never prints."""
import html
from typing import Any, Dict, List

from .layout import PAPER, safe_url
from .text import grade_label, plain, safe_inline

STYLE = """
:root { color-scheme: light; --size: %(size)spt; --leading: %(leading)s; --w: %(width)spt; --h: %(height)spt; }
@page { size: %(paper)s; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; background: #e9ebef; font: 14px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: #1c2430; }
.bar { position: sticky; top: 0; z-index: 2; display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; padding: 10px 20px;
  background: #fff; border-bottom: 1px solid #d5dae1; }
.bar strong { font-weight: 600; }
.bar .grow { flex: 1; }
.fit { font-variant-numeric: tabular-nums; color: #166046; }
.fit.over { color: #b3261e; font-weight: 600; }
.bar button { font: inherit; min-height: 36px; padding: 0 14px; border-radius: 8px; border: 1px solid #b9c1cc; background: #fff; color: inherit; cursor: pointer; }
.bar button:hover { background: #f3f5f8; }
.bar button[aria-pressed=true] { background: #e3edff; border-color: #1f5fd0; }
.bar button.main { background: #1f5fd0; border-color: #1f5fd0; color: #fff; }
.bar button.main:hover { background: #194fae; }
.bar button:focus-visible { outline: 3px solid #8db4f7; outline-offset: 2px; }
.scroll { overflow-x: auto; padding: 24px 12px 48px; }
.page { width: var(--w); min-height: var(--h); margin: 0 auto; padding: 28pt 36pt; background: #fff; color: #000; box-shadow: 0 2px 14px rgba(20, 30, 50, .16);
  font: var(--size)/var(--leading) "Times New Roman", Times, "Liberation Serif", serif; }
.page[contenteditable=true] { outline: 2px solid #1f5fd0; outline-offset: 4px; }
.page h1 { font-size: 19pt; line-height: 1.1; text-align: center; margin: 0; }
.page .contact { text-align: center; margin: 2pt 0 0; }
.page a { color: #05459e; }
.page h2 { font-size: calc(var(--size) + .6pt); line-height: 1.12; text-transform: uppercase; margin: 5pt 0 1.5pt; padding-bottom: 1pt; border-bottom: .8pt solid #000; }
.page p { margin: 0; text-align: justify; }
.page .row { display: flex; justify-content: space-between; gap: 12pt; }
.page .row span:last-child { white-space: nowrap; }
.page .sub { font-style: italic; }
.page ul { margin: 0 0 1pt; padding-left: 13pt; }
.page li { margin: 0 0 .7pt; text-align: justify; }
@media print { body { background: #fff; } .bar { display: none; } .scroll { padding: 0; overflow: visible; } .page { margin: 0; box-shadow: none; outline: 0 !important; } }
"""

SCRIPT = """
const page = document.querySelector('.page'), fit = document.querySelector('.fit'), edit = document.getElementById('edit');
function share_used() {
  page.style.minHeight = '0';
  const share = page.offsetHeight / (parseFloat(getComputedStyle(page).getPropertyValue('--h')) * 96 / 72);
  page.style.minHeight = '';
  return share;
}
function check() {
  const share = share_used();
  fit.textContent = share <= 1 ? 'Fits one page (' + Math.round(share * 100) + '% full)' : 'Runs ' + Math.round((share - 1) * 100) + '% past one page';
  fit.classList.toggle('over', share > 1);
}
edit.addEventListener('click', () => {
  const on = page.contentEditable !== 'true';
  page.contentEditable = on; edit.setAttribute('aria-pressed', on); edit.textContent = on ? 'Done editing' : 'Edit text';
  if (on) page.focus();
});
document.getElementById('print').addEventListener('click', () => window.print());
page.addEventListener('input', check);
// Browsers space text slightly differently from the PDF, so nudge the type down if needed.
let size = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--size'));
while (share_used() > 1 && size > 9) document.documentElement.style.setProperty('--size', (size = Math.round(size * 10 - 1) / 10) + 'pt');
check();
"""


def _bullets(items: List[str]) -> str:
    lines = "".join(f"<li>{safe_inline(b)}</li>" for b in items or [] if plain(b))
    return f"<ul>{lines}</ul>" if lines else ""


def _row(left: Any, right: Any, kind: str = "") -> str:
    tag = "span" if kind else "b"
    if not plain(left) and not plain(right):
        return ""
    return f'<div class="row {kind}"><{tag}>{html.escape(plain(left))}</{tag}><span>{"" if kind else "<b>"}{html.escape(plain(right))}{"" if kind else "</b>"}</span></div>'


def body(resume: Dict[str, Any]) -> str:
    info = resume.get("personal_info") or {}
    email = plain(info.get("email"))
    contact = [f'<a href="{html.escape(safe_url("mailto:" + email))}">{html.escape(email)}</a>'] if email else []
    contact += [html.escape(plain(info[k])) for k in ("phone", "location") if plain(info.get(k))]
    contact += [f'<a href="{html.escape(safe_url(info.get(k)))}">{name}</a>' for k, name in (("linkedin", "LinkedIn"), ("github", "GitHub"), ("website", "Portfolio")) if safe_url(info.get(k))]
    out = [f"<h1>{html.escape(plain(info.get('name')))}</h1>", f'<div class="contact">{" &nbsp;|&nbsp; ".join(contact)}</div>']
    if plain(resume.get("summary")):
        out.append(f"<h2>Summary</h2><p>{safe_inline(resume['summary'])}</p>")
    if resume.get("education"):
        out.append("<h2>Education</h2>")
        for item in resume["education"]:
            detail = " | ".join(filter(None, [plain(item.get("degree")), grade_label(item.get("gpa"))]))
            out.append(_row(item.get("institution"), item.get("duration")) + _row(detail, item.get("location"), "sub"))
    for key, title in (("coursework", "Relevant Coursework"), ("skills", "Skills")):
        rows = [f"<li><b>{html.escape(plain(e.get('category')))}:</b> {safe_inline(e['entries'])}</li>" for e in resume.get(key) or [] if plain(e.get("entries"))]
        if rows:
            out.append(f"<h2>{title}</h2><ul>{''.join(rows)}</ul>")
    if resume.get("experiences"):
        out.append("<h2>Experience</h2>")
        for item in resume["experiences"]:
            out.append(_row(item.get("role"), item.get("duration")) + _row(item.get("company"), item.get("location"), "sub") + _bullets(item.get("bullets")))
    if resume.get("projects"):
        out.append("<h2>Projects</h2>")
        for item in resume["projects"]:
            context = f" &mdash; {html.escape(plain(item['context']))}" if plain(item.get("context")) else ""
            out.append(f"<div><b>{html.escape(plain(item.get('title')))}</b>{context}</div>{_bullets(item.get('bullets'))}")
    for key, title in (("patents_certifications", "Patents &amp; Certifications"), ("pors_achievements", "Leadership &amp; Achievements"), ("awards_medals", "Awards")):
        rows = []
        for item in resume.get(key) or []:
            name = ", ".join(filter(None, [plain(item.get("type")) if key == "patents_certifications" else "", plain(item.get("title"))]))
            rows.append(f"<li><b>{html.escape(name)}{':' if plain(item.get('details')) else ''}</b> {safe_inline(item.get('details'))}</li>")
        if rows:
            out.append(f"<h2>{title}</h2><ul>{''.join(rows)}</ul>")
    return "\n".join(out)


def render(resume: Dict[str, Any], font_size: float, line_height: float, paper: str = "a4", toolbar: bool = True) -> str:
    """A complete HTML page. Without the toolbar it is only the sheet, for showing inside another page."""
    width, height = PAPER[paper]
    style = STYLE % {"size": f"{font_size:g}", "leading": f"{line_height:g}", "width": width, "height": height, "paper": "A4" if paper == "a4" else "letter"}
    name = html.escape(plain((resume.get("personal_info") or {}).get("name")) or "Resume")
    target = html.escape(plain(resume.get("target_title")))
    heading = f"{name}, {target}" if target else name
    if toolbar:
        bar = (
            f'<div class="bar"><strong>{heading}</strong><span class="fit" role="status"></span><span class="grow"></span>'
            '<button id="edit" type="button" aria-pressed="false">Edit text</button><button id="print" class="main" type="button">Print or save PDF</button></div>\n'
        )
        script = f"<script>{SCRIPT}</script>\n"
    else:
        style += ".scroll { padding: 0; overflow: visible; } .page { margin: 0; box-shadow: none; }\n"
        bar = script = ""
    return (
        f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{name} - Resume</title>\n<style>{style}</style>\n</head>\n<body>\n{bar}"
        f'<div class="scroll"><main class="page">\n{body(resume)}\n</main></div>\n{script}</body>\n</html>\n'
    )
