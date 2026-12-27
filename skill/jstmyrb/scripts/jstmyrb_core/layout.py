"""One-page resume layout and PDF output.

Text is measured with the standard Times metrics, so the page height is known
exactly before anything is written. The PDF has real, selectable text.
"""
import json
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Set, Tuple

from .text import grade_label, plain, runs

PAPER = {"a4": (595.28, 841.89), "letter": (612.0, 792.0)}
MIN_FONT, MAX_FONT = 9.0, 10.8
MARGIN_X, MARGIN_Y = 36.0, 28.0
LINK_COLOR = (0.02, 0.27, 0.68)

with open(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "times_widths.json"), encoding="utf-8") as _handle:
    _WIDTHS = {name: row for name, row in json.load(_handle).items() if isinstance(row, list)}

FONT_OBJECTS = {"regular": ("F1", "Times-Roman"), "bold": ("F2", "Times-Bold"), "italic": ("F3", "Times-Italic"), "bolditalic": ("F4", "Times-BoldItalic")}

# Characters outside the PDF standard encoding, written in a form it can show.
_REPLACE = {
    "₹": "Rs. ", "→": "->", "←": "<-", "↑": "up ", "↓": "down ", "≥": ">=", "≤": "<=", "≈": "~", "≠": "!=", "−": "-",
    "‑": "-", "‐": "-", "μ": "µ", "∼": "~", "✓": "", "★": "*", "σ": "sigma", "α": "alpha", "β": "beta", "λ": "lambda",
    "Δ": "delta ", "π": "pi", "∞": "infinity", "√": "sqrt", "\u200b": "", "\ufeff": "", "\u00a0": " ", "\u2009": " ", "\u202f": " ",
}


def encode(text: str, unsupported: Optional[Set[str]] = None) -> bytes:
    """Convert text to the PDF standard encoding, recording anything that had to be dropped."""
    out = bytearray()
    for char in text:
        char = _REPLACE.get(char, char)
        try:
            out += char.encode("cp1252")
            continue
        except UnicodeEncodeError:
            pass
        simple = "".join(c for c in unicodedata.normalize("NFKD", char) if not unicodedata.combining(c))
        try:
            out += simple.encode("cp1252")
        except UnicodeEncodeError:
            if unsupported is not None and unicodedata.category(char)[0] not in "MC":
                unsupported.add(char)
    return bytes(b for b in out if b >= 32)


def text_width(data: bytes, font: str, size: float) -> float:
    row = _WIDTHS[font]
    return sum(row[b - 32] for b in data) * size / 1000


def safe_url(value: Any) -> str:
    """Only http, https and mailto links are written into documents."""
    url = plain(value)
    if not url:
        return ""
    if re.match(r"^(https?://|mailto:)", url, re.IGNORECASE):
        return url
    return f"https://{url}" if re.match(r"^[\w-]+(\.[\w-]+)+(/\S*)?$", url) else ""


class Page:
    """Places text on a single page and keeps track of the height used."""

    def __init__(self, resume: Dict[str, Any], font_size: float, line_height: float, paper: str = "a4", spread: float = 0.0):
        self.width, self.height = PAPER[paper]
        self.font_size, self.line_height = font_size, line_height
        self.size, self.leading, self.spread = font_size, font_size * line_height, spread
        self.left, self.right = MARGIN_X, self.width - MARGIN_X
        self.y = MARGIN_Y
        self.ops: List[str] = []
        self.links: List[Tuple[float, float, float, float, str]] = []
        self.unsupported: Set[str] = set()
        self.sections = 0
        self._build(resume)
        self.used = self.y + MARGIN_Y

    # -- drawing ---------------------------------------------------------
    def _show(self, x: float, baseline: float, pieces: List[Tuple[bytes, str]], size: float, word_space: float = 0.0, color=None) -> None:
        parts = ["BT"]
        if color:
            parts.append("%.3f %.3f %.3f rg" % color)
        if word_space:
            parts.append(f"{word_space:.4f} Tw")
        parts.append(f"1 0 0 1 {x:.2f} {self.height - baseline:.2f} Tm")
        for data, font in pieces:
            escaped = data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").decode("latin-1")
            parts.append(f"/{FONT_OBJECTS[font][0]} {size:.2f} Tf ({escaped}) Tj")
        if word_space:
            parts.append("0 Tw")
        if color:
            parts.append("0 0 0 rg")
        parts.append("ET")
        self.ops.append(" ".join(parts))

    def _wrap(self, value: List[Tuple[str, str]], width: float, size: float) -> List[List[List[Tuple[bytes, str]]]]:
        """Break styled text into lines; a line is a list of words, a word a list of (bytes, font)."""
        words: List[List[Tuple[bytes, str]]] = [[]]
        for text, font in value:
            chunks = encode(text, self.unsupported).split(b" ")
            for index, chunk in enumerate(chunks):
                if index and words[-1]:
                    words.append([])
                if chunk:
                    words[-1].append((chunk, font))
        lines: List[List[List[Tuple[bytes, str]]]] = [[]]
        used, space = 0.0, text_width(b" ", "regular", size)
        for word in filter(None, words):
            length = sum(text_width(d, f, size) for d, f in word)
            if length > width:  # an unbreakable token wider than the line, such as a long URL
                word, length = self._split_long(word, width, size, lines)
                used = 0.0 if not lines[-1] else used
            if lines[-1] and used + space + length > width:
                lines.append([])
                used = 0.0
            used += length + (space if lines[-1] else 0)
            lines[-1].append(word)
        return [line for line in lines if line]

    def _split_long(self, word, width, size, lines):
        if lines[-1]:
            lines.append([])
        current: List[Tuple[bytes, str]] = []
        used = 0.0
        for data, font in word:
            for code in data:
                step = text_width(bytes([code]), font, size)
                if used + step > width:
                    lines[-1].append(current)
                    lines.append([])
                    current, used = [], 0.0
                if current and current[-1][1] == font:
                    current[-1] = (current[-1][0] + bytes([code]), font)
                else:
                    current.append((bytes([code]), font))
                used += step
        return current, used

    def _paragraph(self, value: List[Tuple[str, str]], x: float, width: float, justify: bool = True, bullet: bool = False) -> None:
        lines = self._wrap(value, width, self.size)
        space = text_width(b" ", "regular", self.size)
        for index, line in enumerate(lines):
            self.y += self.leading
            baseline = self.y - (self.leading - self.size) / 2 - self.size * 0.22
            if bullet and index == 0:
                self._show(x - 9, baseline, [(b"\x95", "regular")], self.size)
            pieces: List[Tuple[bytes, str]] = []
            for number, word in enumerate(line):
                for data, font in word:
                    if pieces and pieces[-1][1] == font:
                        pieces[-1] = (pieces[-1][0] + data, font)
                    else:
                        pieces.append((data, font))
                if number < len(line) - 1:  # spaces are always regular so they stay equal
                    if pieces[-1][1] == "regular":
                        pieces[-1] = (pieces[-1][0] + b" ", "regular")
                    else:
                        pieces.append((b" ", "regular"))
            natural = sum(text_width(d, f, self.size) for d, f in pieces)
            gaps = len(line) - 1
            stretch = (width - natural) / gaps if justify and index < len(lines) - 1 and gaps else 0
            self._show(x, baseline, pieces, self.size, stretch if stretch < space * 2 else 0)

    def _row(self, left: List[Tuple[str, str]], right: str, right_font: str) -> None:
        """Left text with a right-aligned label (dates, place) on its first line."""
        data = encode(plain(right), self.unsupported)
        width = text_width(data, right_font, self.size)
        top = self.y
        self._paragraph(left, self.left, self.right - self.left - (width + 12 if data else 0), justify=False)
        if data:
            baseline = top + self.leading - (self.leading - self.size) / 2 - self.size * 0.22
            self._show(self.right - width, baseline, [(data, right_font)], self.size)
            self.y = max(self.y, top + self.leading)

    def _heading(self, title: str) -> None:
        size = self.size + 0.6
        self.y += 4.2 + self.spread + size * 1.12
        self.sections += 1
        self._show(self.left, self.y - size * 0.18, [(encode(title.upper()), "bold")], size)
        self.y += 1.4
        self.ops.append(f"0.8 w {self.left:.2f} {self.height - self.y:.2f} m {self.right:.2f} {self.height - self.y:.2f} l S")
        self.y += 0.8

    def _bullets(self, bullets: List[str]) -> None:
        for bullet in bullets or []:
            if plain(bullet):
                self._paragraph([(t, "bold" if b else "regular") for t, b in runs(bullet)], self.left + 13, self.right - self.left - 13, bullet=True)
                self.y += 0.7

    def _labelled(self, label: str, text: str) -> None:
        if plain(text):
            value = [(f"{plain(label)}: ", "bold")] if plain(label) else []
            self._paragraph([*value, *((t, "bold" if b else "regular") for t, b in runs(text))], self.left + 13, self.right - self.left - 13, bullet=True)
            self.y += 0.5

    # -- content ---------------------------------------------------------
    def _header(self, info: Dict[str, Any]) -> None:
        name = encode(plain(info.get("name")), self.unsupported)
        size = 19.0
        while size > 12 and text_width(name, "bold", size) > self.right - self.left:
            size -= 0.5
        self.y += size
        self._show((self.width - text_width(name, "bold", size)) / 2, self.y - 1, [(name, "bold")], size)

        email = plain(info.get("email"))
        items = [(email, safe_url(f"mailto:{email}") if email else ""), (plain(info.get("phone")), ""), (plain(info.get("location")), "")]
        for key, label in (("linkedin", "LinkedIn"), ("github", "GitHub"), ("website", "Portfolio")):
            url = safe_url(info.get(key))
            if url:
                items.append((label, url))
        shown = [(encode(label, self.unsupported), url) for label, url in items if label]
        if not shown:
            return
        gap, small = "   |   ".encode(), self.size
        def total():
            return sum(text_width(d, "regular", small) for d, _ in shown) + text_width(gap, "regular", small) * (len(shown) - 1)
        while total() > self.right - self.left and small > 7.5:
            small -= 0.25
        self.y += small * 1.3
        x, baseline = (self.width - total()) / 2, self.y - 1.5
        for index, (data, url) in enumerate(shown):
            if index:
                self._show(x, baseline, [(gap, "regular")], small)
                x += text_width(gap, "regular", small)
            width = text_width(data, "regular", small)
            self._show(x, baseline, [(data, "regular")], small, color=LINK_COLOR if url else None)
            if url:
                self.links.append((x, baseline + 2, x + width, baseline - small * 0.8, url))
            x += width

    def _build(self, resume: Dict[str, Any]) -> None:
        self._header(resume.get("personal_info") or {})
        if plain(resume.get("summary")):
            self._heading("Summary")
            self._paragraph([(t, "bold" if b else "regular") for t, b in runs(resume["summary"])], self.left, self.right - self.left)
        if resume.get("education"):
            self._heading("Education")
            for item in resume["education"]:
                self._row([(plain(item.get("institution")), "bold")], item.get("duration", ""), "bold")
                detail = " | ".join(filter(None, [plain(item.get("degree")), grade_label(item.get("gpa"))]))
                if detail or plain(item.get("location")):
                    self._row([(detail, "italic")], item.get("location", ""), "italic")
        for key, title in (("coursework", "Relevant Coursework"), ("skills", "Skills")):
            entries = [e for e in resume.get(key) or [] if plain(e.get("entries"))]
            if entries:
                self._heading(title)
                for entry in entries:
                    self._labelled(entry.get("category", ""), entry["entries"])
        if resume.get("experiences"):
            self._heading("Experience")
            for item in resume["experiences"]:
                self._row([(plain(item.get("role")), "bold")], item.get("duration", ""), "bold")
                if plain(item.get("company")) or plain(item.get("location")):
                    self._row([(plain(item.get("company")), "italic")], item.get("location", ""), "italic")
                self._bullets(item.get("bullets"))
                self.y += 1 + self.spread / 4
        if resume.get("projects"):
            self._heading("Projects")
            for item in resume["projects"]:
                context = plain(item.get("context"))
                self._paragraph([(plain(item.get("title")), "bold"), (f" — {context}" if context else "", "regular")], self.left, self.right - self.left, justify=False)
                self._bullets(item.get("bullets"))
                self.y += 1 + self.spread / 4
        for key, title in (("patents_certifications", "Patents & Certifications"), ("pors_achievements", "Leadership & Achievements"), ("awards_medals", "Awards")):
            if resume.get(key):
                self._heading(title)
                for item in resume[key]:
                    label = plain(item.get("title"))
                    if key == "patents_certifications" and plain(item.get("type")):
                        label = f"{plain(item['type'])}, {label}"
                    if plain(item.get("details")):
                        self._labelled(label, item["details"])
                    else:
                        self._paragraph([(label, "bold")], self.left + 13, self.right - self.left - 13, bullet=True)

    # -- output ----------------------------------------------------------
    @property
    def fill(self) -> float:
        return self.used / self.height

    def to_pdf(self, title: str = "Resume", author: str = "") -> bytes:
        def string(value: str) -> str:
            return "<FEFF" + value.encode("utf-16-be").hex().upper() + ">"

        content = ("0 0 0 rg 0 0 0 RG\n" + "\n".join(self.ops)).encode("latin-1")
        annotations = []
        for x1, bottom, x2, top, url in self.links:
            target = re.sub(r"([()\\])", r"\\\1", url.encode("ascii", "ignore").decode())
            annotations.append(
                f"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [{x1:.2f} {self.height - bottom:.2f} {x2:.2f} {self.height - top:.2f}] "
                f"/A << /S /URI /URI ({target}) >> >>"
            )
        first_font = 5
        fonts = " ".join(f"/{alias} {first_font + i} 0 R" for i, (alias, _) in enumerate(FONT_OBJECTS.values()))
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R /Lang (en) >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.width} {self.height}] /Contents 4 0 R "
            f"/Resources << /Font << {fonts} >> >> /Annots [{' '.join(annotations)}] >>".encode("latin-1"),
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            *(
                f"<< /Type /Font /Subtype /Type1 /BaseFont /{name} /Encoding /WinAnsiEncoding >>".encode()
                for _, name in FONT_OBJECTS.values()
            ),
            f"<< /Title {string(title)} /Author {string(author)} /Creator (jstMyRB) >>".encode(),
        ]
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for number, body in enumerate(objects, 1):
            offsets.append(len(out))
            out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
        start = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
        out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
        out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, len(objects), start)
        return bytes(out)


def best_fit(resume: Dict[str, Any], paper: str = "a4", font_size: Optional[float] = None, line_height: Optional[float] = None) -> Page:
    """Largest readable type that fits one page. If nothing fits, the smallest is returned (fill > 1)."""
    if font_size and line_height:
        return Page(resume, font_size, line_height, paper)
    steps = round((MAX_FONT - MIN_FONT) * 10)
    sizes = [font_size] if font_size else [round(MAX_FONT - i / 10, 1) for i in range(steps + 1)]
    for size in sizes:
        for leading in [line_height] if line_height else (1.16, 1.10):
            page = Page(resume, size, leading, paper)
            if page.fill <= 1:
                if not line_height:  # use what is left: first the line height, then the space between sections
                    for looser in (1.28, 1.24, 1.20, 1.18):
                        trial = Page(resume, size, looser, paper)
                        if looser > leading and trial.fill <= 1:
                            page, leading = trial, looser
                            break
                    room = (page.height - page.used) / max(1, page.sections * 1.6)
                    trial = Page(resume, size, leading, paper, spread=min(6.0, room))
                    page = trial if trial.fill <= 1 else page
                return page
    return Page(resume, sizes[-1], line_height or 1.10, paper)
