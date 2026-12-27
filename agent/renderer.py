"""Turns resume data into HTML, PDF and LaTeX."""
import os
from typing import Any, Dict, List, Optional

from agent.skill_core import document, exports, layout, text, webpage
from path_utils import get_writable_dir

_LATEX = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
    "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}", "|": r"\textbar{}",
}


def latex_text(value: Any) -> str:
    """Plain text with every LaTeX special character escaped."""
    readable = layout.encode(text.plain(value)).decode("cp1252")
    return "".join(_LATEX.get(char, char) for char in readable)


def latex_rich(value: Any) -> str:
    """Text in which <b> becomes bold."""
    parts = []
    for piece, bold in text.runs(value):
        readable = "".join(_LATEX.get(c, c) for c in layout.encode(piece).decode("cp1252"))
        parts.append(rf"\textbf{{{readable}}}" if bold else readable)
    return "".join(parts)


def latex_link(url: str, label: str) -> str:
    safe = "".join({"%": r"\%", "#": r"\#", "&": r"\&", "\\": "", "{": "", "}": ""}.get(c, c) for c in url)
    return rf"\href{{{safe}}}{{{latex_text(label)}}}"


class ResumeRenderer:
    def __init__(self, output_dir: Optional[str] = None):
        self.output_dir = output_dir or get_writable_dir("output")

    def page(self, resume: Dict[str, Any], font_size: Optional[float] = None, line_height: Optional[float] = None, paper: str = "a4") -> layout.Page:
        """The measured page. Sizes left as None are chosen to fill the page."""
        return layout.best_fit(resume, paper, font_size, line_height)

    def render_html(self, resume: Dict[str, Any], page: layout.Page, paper: str = "a4", toolbar: bool = True) -> str:
        return webpage.render(resume, page.font_size, page.line_height, paper, toolbar)

    def render_pdf(self, resume: Dict[str, Any], page: layout.Page) -> bytes:
        name = text.plain((resume.get("personal_info") or {}).get("name"))
        return page.to_pdf(title=f"{name} - Resume" if name else "Resume", author=name)

    def render_docx(self, resume: Dict[str, Any], page: layout.Page, paper: str = "a4") -> bytes:
        return exports.to_docx(resume, page.font_size, page.line_height, paper)

    def render_latex(self, resume: Dict[str, Any], font_size: float = 10, paper: str = "a4", line_height: float = 1.15) -> str:
        style, content = document.style_of(resume), document.outline(resume)
        leading = font_size * line_height * 0.97  # LaTeX adds a little space of its own around lists
        centered, band, sans = style["align"] == "center", style["band"], style["font"] == "sans"
        contact = [latex_link(layout.safe_url(link), label) if link else latex_text(label) for label, link in content["contact"] if link == "" or layout.safe_url(link)]
        title_format = r"\centering" if style["heading"] == "centered" else ""
        tex = [
            rf"\documentclass[10pt,{'a4paper' if paper == 'a4' else 'letterpaper'}]{{extarticle}}",
            r"\usepackage[T1]{fontenc}",
            r"\usepackage[utf8]{inputenc}",
            r"\usepackage{textcomp}",
            r"\usepackage[margin=0.42in]{geometry}",
            *([r"\usepackage[scaled=0.92]{helvet}", r"\renewcommand{\familydefault}{\sfdefault}"] if sans else [r"\usepackage{mathptmx}"]),
            r"\usepackage{enumitem}",
            r"\usepackage{titlesec}",
            r"\usepackage{xcolor}",
            rf"\definecolor{{accent}}{{HTML}}{{{style['accent'][1:].upper()}}}",
            rf"\usepackage[colorlinks=true,urlcolor={'white' if band else 'blue' if style['accent'] == '#000000' else 'accent'}]{{hyperref}}",
            r"\pagestyle{empty}",
            r"\setlength{\parindent}{0pt}",
            r"\setlist[itemize]{leftmargin=*, nosep, topsep=1pt, itemsep=1pt}",
            rf"\titleformat{{\section}}{{\normalsize\bfseries\color{{accent}}{title_format}\uppercase}}{{}}{{0em}}{{}}" + ("" if style["heading"] == "plain" else r"[\titlerule]"),
            r"\titlespacing*{\section}{0pt}{4pt}{3pt}",
            rf"\renewcommand{{\normalsize}}{{\fontsize{{{font_size:g}}}{{{leading:.2f}}}\selectfont}}",
            r"\begin{document}",
            r"\normalsize",
        ]
        header = [rf"{{\LARGE \textbf{{{latex_text(content['name'])}}}}}"]
        if centered:
            header[0] = rf"\textcolor{{accent}}{{{header[0]}}}"
        if content["headline"]:
            header.append(latex_text(content["headline"]))
        if contact:
            header.append(r" \textbar{} ".join(contact))
        lines = " \\\\\n".join(f"  {line}" for line in header)
        if band:
            tex += [r"\noindent\colorbox{accent}{\begin{minipage}{\dimexpr\textwidth-2\fboxsep}\color{white}\vspace{4pt}", lines, r"\vspace{4pt}\end{minipage}}"]
        elif centered:
            tex += [r"\begin{center}", lines, r"\end{center}", r"\vspace{-6pt}"]
        else:
            tex += [r"{\color{accent}", header[0] + r"}\par", *(line + r"\par" for line in header[1:])]

        def items(rows: List[str]) -> None:
            if rows:  # an empty itemize is a LaTeX error
                tex.extend([r"\begin{itemize}", *(rf"  \item {row}" for row in rows), r"\end{itemize}"])

        def row(left: str, right: str, kind: str) -> str:
            return rf"\{kind}{{{left}}}" + (rf" \hfill \{kind}{{{right}}}" if right else "")

        for section in content["sections"]:
            tex += ["", rf"\section{{{latex_text(section['title'])}}}"]
            labelled = []
            for block in section["blocks"]:
                if block["kind"] == "text":
                    tex.append(latex_rich(block["text"]))
                elif block["kind"] == "item":
                    colon = ":" if block["label"] and text.plain(block["text"]) else ""
                    # A row that starts with "[" would be read as the \item option.
                    labelled.append(rf"\textbf{{{latex_text(block['label'])}{colon}}} {latex_rich(block['text'])}".rstrip())
                else:
                    context = f" --- {latex_text(block['context'])}" if block["context"] else ""
                    first = row(latex_text(block["title"]), latex_text(block["date"]), "textbf")
                    tex.append((rf"\textbf{{{latex_text(block['title'])}}}{context}" if context else first) + r"\par")
                    if block["subtitle"] or block["place"]:
                        tex.append(row(latex_text(block["subtitle"]), latex_text(block["place"]), "textit") + r"\par")
                    items(["{}" + latex_rich(b) for b in block["bullets"]])
            items(labelled)
        tex += ["", r"\end{document}", ""]
        return "\n".join(tex)

    def save_outputs(self, prefix: str, resume: Dict[str, Any], paper: str = "a4") -> Dict[str, str]:
        """Write PDF, HTML and LaTeX files and return their paths."""
        os.makedirs(self.output_dir, exist_ok=True)
        page = self.page(resume, paper=paper)
        contents = {"pdf": self.render_pdf(resume, page), "html": self.render_html(resume, page, paper).encode("utf-8"),
                    "tex": self.render_latex(resume, page.font_size, paper, page.line_height).encode("utf-8")}
        paths = {}
        for kind, data in contents.items():
            paths[kind] = os.path.join(self.output_dir, f"{prefix}.{kind}")
            with open(paths[kind], "wb") as handle:
                handle.write(data)
        return paths
