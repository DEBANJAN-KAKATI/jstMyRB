"""Turns resume data into HTML, PDF and LaTeX."""
import os
from typing import Any, Dict, List, Optional

from agent.skill_core import layout, text, webpage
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

    def render_latex(self, resume: Dict[str, Any], font_size: float = 10, paper: str = "a4") -> str:
        size = min((9, 10, 11), key=lambda option: abs(option - font_size))
        info = resume.get("personal_info") or {}
        email = text.plain(info.get("email"))
        contact = [latex_link(f"mailto:{email}", email)] if email else []
        contact += [latex_text(info[key]) for key in ("phone", "location") if text.plain(info.get(key))]
        contact += [latex_link(layout.safe_url(info.get(key)), label) for key, label in (("linkedin", "LinkedIn"), ("github", "GitHub"), ("website", "Portfolio")) if layout.safe_url(info.get(key))]
        tex = [
            rf"\documentclass[{size}pt,{'a4paper' if paper == 'a4' else 'letterpaper'}]{{extarticle}}",
            r"\usepackage[T1]{fontenc}",
            r"\usepackage[utf8]{inputenc}",
            r"\usepackage{textcomp}",
            r"\usepackage[margin=0.42in]{geometry}",
            r"\usepackage{mathptmx}",
            r"\usepackage{enumitem}",
            r"\usepackage{titlesec}",
            r"\usepackage{xcolor}",
            r"\usepackage[colorlinks=true,urlcolor=blue]{hyperref}",
            r"\pagestyle{empty}",
            r"\setlength{\parindent}{0pt}",
            r"\setlist[itemize]{leftmargin=*, nosep, topsep=1pt, itemsep=1pt}",
            r"\titleformat{\section}{\normalsize\bfseries\uppercase}{}{0em}{}[\titlerule]",
            r"\titlespacing*{\section}{0pt}{5pt}{2pt}",
            r"\begin{document}",
            r"\begin{center}",
            rf"  {{\LARGE \textbf{{{latex_text(info.get('name'))}}}}}" + (r" \\ \vspace{2pt}" if contact else ""),
        ]
        if contact:
            tex.append("  " + r" \textbar{} ".join(contact))
        tex += [r"\end{center}", r"\vspace{-6pt}"]

        def section(title: str) -> None:
            tex.extend(["", rf"\section{{{title}}}"])

        def items(lines: List[str]) -> None:
            if lines:  # an empty itemize is a LaTeX error
                tex.extend([r"\begin{itemize}", *(rf"  \item {line}" for line in lines), r"\end{itemize}"])

        def row(left: str, right: str, style: str) -> str:
            return rf"\{style}{{{left}}}" + (rf" \hfill \{style}{{{right}}}" if right else "")

        if text.plain(resume.get("summary")):
            section("Summary")
            tex.append(latex_rich(resume["summary"]))
        if resume.get("education"):
            section("Education")
            for item in resume["education"]:
                detail = " | ".join(filter(None, [text.plain(item.get("degree")), text.grade_label(item.get("gpa"))]))
                tex.append(row(latex_text(item.get("institution")), latex_text(item.get("duration")), "textbf") + r"\par")
                if detail or text.plain(item.get("location")):
                    tex.append(row(latex_text(detail), latex_text(item.get("location")), "textit") + r"\par")
        for key, title in (("coursework", "Relevant Coursework"), ("skills", "Skills")):
            rows = [e for e in resume.get(key) or [] if text.plain(e.get("entries"))]
            if rows:
                section(title)
                items([rf"\textbf{{{latex_text(e.get('category'))}:}} {latex_rich(e['entries'])}" for e in rows])
        if resume.get("experiences"):
            section("Experience")
            for item in resume["experiences"]:
                tex.append(row(latex_text(item.get("role")), latex_text(item.get("duration")), "textbf") + r"\par")
                tex.append(row(latex_text(item.get("company")), latex_text(item.get("location")), "textit") + r"\par")
                items([latex_rich(b) for b in item.get("bullets") or [] if text.plain(b)])
        if resume.get("projects"):
            section("Projects")
            for item in resume["projects"]:
                context = f" --- {latex_text(item['context'])}" if text.plain(item.get("context")) else ""
                tex.append(rf"\textbf{{{latex_text(item.get('title'))}}}{context}\par")
                items([latex_rich(b) for b in item.get("bullets") or [] if text.plain(b)])
        for key, title in (("patents_certifications", r"Patents \& Certifications"), ("pors_achievements", r"Leadership \& Achievements"), ("awards_medals", "Awards")):
            if resume.get(key):
                section(title)
                lines = []
                for item in resume[key]:
                    name = ", ".join(filter(None, [latex_text(item.get("type")) if key == "patents_certifications" else "", latex_text(item.get("title"))]))
                    lines.append(rf"\textbf{{{name}:}} {latex_rich(item['details'])}" if text.plain(item.get("details")) else rf"\textbf{{{name}}}")
                items(lines)
        tex += ["", r"\end{document}", ""]
        return "\n".join(tex)

    def save_outputs(self, prefix: str, resume: Dict[str, Any], paper: str = "a4") -> Dict[str, str]:
        """Write PDF, HTML and LaTeX files and return their paths."""
        os.makedirs(self.output_dir, exist_ok=True)
        page = self.page(resume, paper=paper)
        contents = {"pdf": self.render_pdf(resume, page), "html": self.render_html(resume, page, paper).encode("utf-8"),
                    "tex": self.render_latex(resume, page.font_size, paper).encode("utf-8")}
        paths = {}
        for kind, data in contents.items():
            paths[kind] = os.path.join(self.output_dir, f"{prefix}.{kind}")
            with open(paths[kind], "wb") as handle:
                handle.write(data)
        return paths
