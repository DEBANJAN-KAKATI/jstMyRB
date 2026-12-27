"""The HTML version: the same page with a small on-screen toolbar that never prints."""
import html
from typing import Any, Dict, List

from .document import outline, style_of
from .layout import PAPER, safe_url
from .text import plain, safe_inline

STYLE = """
:root { color-scheme: light; --font: %(font)s; --accent: %(accent)s; --link: %(link)s; --size: %(size)spt; --leading: %(leading)s; --w: %(width)spt; --h: %(height)spt; }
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
  font: var(--size)/var(--leading) var(--font); }
.page[contenteditable=true] { outline: 2px solid #1f5fd0; outline-offset: 4px; }
.page h1 { font-size: 19pt; line-height: 1.1; margin: 0; color: var(--accent); }
.page .headline { font-size: calc(var(--size) + .8pt); }
.page .contact { margin: 2pt 0 0; }
.page a { color: var(--link); }
.page h2 { font-size: calc(var(--size) + .6pt); line-height: 1.12; text-transform: uppercase; color: var(--accent); margin: 5pt 0 1.5pt; padding-bottom: 1pt; border-bottom: .8pt solid var(--accent); break-after: avoid; }
.page .row, .page li { break-inside: avoid; }
.page.center header, .page.centered h2 { text-align: center; }
.page.left h1 { font-size: 21pt; }
.page.plain h2 { border-bottom: 0; }
.page.band header { background: var(--accent); color: #fff; margin: -28pt -36pt 0; padding: 28pt 36pt 12pt; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.page.band header h1, .page.band header a { color: #fff; }
.page p { margin: 0; text-align: justify; }
.page .row { display: flex; justify-content: space-between; gap: 12pt; }
.page .row span:last-child { white-space: nowrap; }
.page .sub { font-style: italic; }
.page ul { margin: 0 0 1pt; padding-left: 13pt; }
.page li { margin: 0 0 .7pt; text-align: justify; }
@media print { body { background: #fff; } .bar { display: none; } .scroll { padding: 0; overflow: visible; } .page { margin: 0; box-shadow: none; outline: 0 !important; } }
"""

# A second page needs its own margins when printed.
TWO_PAGES = "@page { margin: 28pt 0; } @page :first { margin-top: 0; } @media print { .page { min-height: 0; padding-bottom: 0; } }\n"
FAMILIES = {"serif": '"Times New Roman", Times, "Liberation Serif", serif', "sans": 'Helvetica, Arial, "Liberation Sans", sans-serif'}

SCRIPT = """
const page = document.querySelector('.page'), pages = Number(page.dataset.pages), fit = document.querySelector('.fit'), edit = document.getElementById('edit');
function share_used() {
  page.style.minHeight = '0';
  const share = page.offsetHeight / (parseFloat(getComputedStyle(page).getPropertyValue('--h')) * 96 / 72) / pages;
  page.style.minHeight = '';
  return share;
}
function check() {
  const share = share_used();
  const room = pages > 1 ? 'two pages' : 'one page';
  fit.textContent = share <= 1 ? 'Fits ' + room + ' (' + Math.round(share * 100) + '% full)' : 'Runs ' + Math.round((share * pages - pages) * 100) + '% of a page past ' + room;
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
    content = outline(resume)
    contact = [f'<a href="{html.escape(safe_url(link))}">{html.escape(label)}</a>' if link else html.escape(label) for label, link in content["contact"] if link == "" or safe_url(link)]
    headline = f'<div class="headline">{html.escape(content["headline"])}</div>' if content["headline"] else ""
    out = [f'<header><h1>{html.escape(content["name"])}</h1>{headline}<div class="contact">{" &nbsp;|&nbsp; ".join(contact)}</div></header>']
    for section in content["sections"]:
        out.append(f'<h2>{html.escape(section["title"])}</h2>')
        rows = []
        for block in section["blocks"]:
            if block["kind"] == "text":
                out.append(f'<p>{safe_inline(block["text"])}</p>')
            elif block["kind"] == "item":
                rows.append(f'<li><b>{html.escape(block["label"])}{":" if plain(block["text"]) and block["label"] else ""}</b> {safe_inline(block["text"])}</li>')
            elif block["context"]:
                out.append(f'<div><b>{html.escape(block["title"])}</b> &mdash; {html.escape(block["context"])}</div>{_bullets(block["bullets"])}')
            else:
                out.append(_row(block["title"], block["date"]) + _row(block["subtitle"], block["place"], "sub") + _bullets(block["bullets"]))
        if rows:
            out.append(f"<ul>{''.join(rows)}</ul>")
    return "\n".join(out)


def render(resume: Dict[str, Any], font_size: float, line_height: float, paper: str = "a4", toolbar: bool = True) -> str:
    """A complete HTML page. Without the toolbar it is only the sheet, for showing inside another page."""
    width, height = PAPER[paper]
    look = style_of(resume)
    size = font_size * (0.92 if look["font"] == "sans" else 1)
    style = STYLE % {"font": FAMILIES[look["font"]], "accent": look["accent"], "link": "#05459e" if look["accent"] == "#000000" else look["accent"], "size": f"{size:.4g}", "leading": f"{line_height:g}", "width": width, "height": height, "paper": "A4" if paper == "a4" else "letter"}
    if look["pages"] > 1:
        style += TWO_PAGES
    page_count = look["pages"]
    classes = " ".join(["page", look["align"], look["heading"], *(["band"] if look["band"] else [])])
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
        f'<div class="scroll"><main class="{classes}" data-pages="{page_count}">\n{body(resume)}\n</main></div>\n{script}</body>\n</html>\n'
    )
