"""Other formats: Word, plain text, Markdown and JSON Resume (jsonresume.org), and reading JSON Resume back."""
import io
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape, quoteattr

from .document import outline, style_of, visible
from .layout import PAPER, safe_url
from .text import plain, runs

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


# -- plain text and Markdown ---------------------------------------------------
def to_text(resume: Dict[str, Any]) -> str:
    """Plain text for application forms that only take pasted text."""
    content = outline(resume)
    links = [plain(link) if link and not link.startswith("mailto:") else label for label, link in content["contact"]]
    groups = [[content["name"], content["headline"], " | ".join(links)]]
    for section in content["sections"]:
        lines = [section["title"].upper()]
        groups.append(lines)
        for block in section["blocks"]:
            if block["kind"] == "text":
                lines.append(plain(block["text"]))
            elif block["kind"] == "item":
                lines.append("- " + ": ".join(filter(None, [block["label"], plain(block["text"])])))
            else:
                lines.append(" | ".join(filter(None, [" - ".join(filter(None, [block["title"], block["context"]])), block["date"]])))
                lines.append(" | ".join(filter(None, [block["subtitle"], block["place"]])))
                lines += [f"- {plain(b)}" for b in block["bullets"]]
    return "\n\n".join("\n".join(filter(None, group)) for group in groups) + "\n"


def _md(value: Any) -> str:
    return re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", plain(value))


def _md_rich(value: Any) -> str:
    out = []
    for piece, bold in runs(value):
        text = re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", piece)
        core = text.strip()
        out.append(text.replace(core, f"**{core}**", 1) if bold and core else text)
    return "".join(out)


def to_markdown(resume: Dict[str, Any]) -> str:
    content = outline(resume)
    contact = [f"[{_md(label)}]({safe_url(link)})" if link and safe_url(link) else _md(label) for label, link in content["contact"]]
    out = [f"# {_md(content['name'])}", ""]
    if content["headline"]:
        out += [_md(content["headline"]), ""]
    out += [" | ".join(contact), ""]
    for section in content["sections"]:
        out += [f"## {_md(section['title'])}", ""]
        for block in section["blocks"]:
            if block["kind"] == "text":
                out += [_md_rich(block["text"]), ""]
            elif block["kind"] == "item":
                out.append(f"- **{_md(block['label'])}{':' if plain(block['text']) else ''}** {_md_rich(block['text'])}".rstrip())
            else:
                out += ["### " + " — ".join(filter(None, [_md(block["title"]), _md(block["context"])])), ""]
                detail = " | ".join(filter(None, [_md(block["subtitle"]), _md(block["date"]), _md(block["place"])]))
                out += [detail, ""] if detail else []
                out += [f"- {_md_rich(b)}" for b in block["bullets"]] + ([""] if block["bullets"] else [])
        if out[-1]:
            out.append("")
    return "\n".join(out).rstrip() + "\n"


# -- Word ------------------------------------------------------------------------
_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def to_docx(resume: Dict[str, Any], font_size: float = 10, line_height: float = 1.15, paper: str = "a4") -> bytes:
    """An editable Word document with real headings, lists and links."""
    style, content = style_of(resume), outline(resume)
    width, height = PAPER[paper]
    accent = style["accent"].lstrip("#").upper()
    link_color = "05459E" if accent == "000000" else accent
    size = font_size * (0.92 if style["font"] == "sans" else 1)
    centered, band = style["align"] == "center", style["band"]
    links: List[str] = []

    def run(text: Any, bold: bool = False, italic: bool = False, color: str = "", points: float = 0) -> str:
        text = _ILLEGAL.sub("", str(text))
        if not text:
            return ""
        props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + (f'<w:color w:val="{color}"/>' if color else "")
        props += f'<w:sz w:val="{round(points * 2)}"/>' if points else ""
        return f'<w:r>{f"<w:rPr>{props}</w:rPr>" if props else ""}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'

    def rich(value: Any) -> str:
        return "".join(run(piece, bold) for piece, bold in runs(value))

    def para(body: str, props: str = "") -> str:
        return f'<w:p>{f"<w:pPr>{props}</w:pPr>" if props else ""}{body}</w:p>'

    def row(left: str, right: str, keep: bool = True) -> str:
        tab = f'<w:tabs><w:tab w:val="right" w:pos="{round((width - 72) * 20)}"/></w:tabs>'
        return para(left + ("<w:r><w:tab/></w:r>" + right if right else ""), ("<w:keepNext/>" if keep else "") + tab)

    ink = "FFFFFF" if band else ""
    shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{accent}"/>' if band else ""
    align = '<w:jc w:val="center"/>' if centered else ""
    body = [para(run(content["name"], True, color=ink or accent, points=19 if centered else 21), '<w:pStyle w:val="Title"/>' + shade + align)]
    if content["headline"]:
        body.append(para(run(content["headline"], color=ink, points=size + 0.8), shade + align))
    contact = []
    for label, target in content["contact"]:
        url = safe_url(target) if target else ""
        if url:
            links.append(url)
            contact.append(f'<w:hyperlink r:id="link{len(links)}">{run(label, color=ink or link_color)}</w:hyperlink>')
        elif not target:
            contact.append(run(label, color=ink))
    if contact:
        body.append(para(run("  |  ", color=ink).join(contact), shade + align))
    for section in content["sections"]:
        heading_align = '<w:jc w:val="center"/>' if style["heading"] == "centered" else ""
        body.append(para(run(section["title"].upper()), '<w:pStyle w:val="Heading1"/>' + heading_align))
        for block in section["blocks"]:
            if block["kind"] == "text":
                body.append(para(rich(block["text"]), '<w:jc w:val="both"/>'))
            elif block["kind"] == "item":
                colon = ": " if plain(block["text"]) and block["label"] else ""
                body.append(para(run(block["label"] + colon, True) + rich(block["text"]), '<w:pStyle w:val="ListBullet"/>'))
            else:
                follows = bool(block["bullets"] or block["subtitle"] or block["place"])
                context = run(f" — {block['context']}") if block["context"] else ""
                body.append(row(run(block["title"], True) + context, run(block["date"], True), follows))
                if block["subtitle"] or block["place"]:
                    body.append(row(run(block["subtitle"], italic=True), run(block["place"], italic=True), bool(block["bullets"])))
                body += [para(rich(b), '<w:pStyle w:val="ListBullet"/>') for b in block["bullets"]]

    page = (f'<w:sectPr><w:pgSz w:w="{round(width * 20)}" w:h="{round(height * 20)}"/>'
            '<w:pgMar w:top="560" w:right="720" w:bottom="560" w:left="720" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>')
    face = "Times New Roman" if style["font"] == "serif" else "Arial"
    rule = f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="{accent}"/></w:pBdr>' if style["heading"] != "plain" else ""
    # Exact line heights, as in the PDF, so that the document breaks at the same place.
    spacing = round(font_size * line_height * 20 * 0.99)
    title = 380 if centered else 420
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        + "".join(f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-{kind}+xml"/>' for path, kind in (
            ("word/document.xml", "officedocument.wordprocessingml.document.main"), ("word/styles.xml", "officedocument.wordprocessingml.styles"),
            ("word/numbering.xml", "officedocument.wordprocessingml.numbering"), ("docProps/core.xml", "package.core-properties"))) + "</Types>",
        "_rels/.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="r2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
        "docProps/core.xml": '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:title>{escape(content["name"])} - Resume</dc:title><dc:creator>{escape(content["name"])}</dc:creator></cp:coreProperties>',
        "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="styles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="numbering" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>'
        + "".join(f'<Relationship Id="link{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target={quoteattr(url)} TargetMode="External"/>' for i, url in enumerate(links, 1))
        + "</Relationships>",
        "word/numbering.xml": f'<w:numbering {_W}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>'
        '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="260" w:hanging="180"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>',
        "word/styles.xml": f'<w:styles {_W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{face}" w:hAnsi="{face}" w:eastAsia="{face}" w:cs="{face}"/><w:sz w:val="{round(size * 2)}"/></w:rPr></w:rPrDefault>'
        f'<w:pPrDefault><w:pPr><w:spacing w:before="0" w:after="0" w:line="{spacing}" w:lineRule="exact"/></w:pPr></w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        f'<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:line="{title}" w:lineRule="exact"/></w:pPr></w:style>'
        f'<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/>{rule}<w:spacing w:before="84" w:after="24" w:line="{round((size + 0.6) * 22.4)}" w:lineRule="exact"/><w:outlineLvl w:val="0"/></w:pPr>'
        f'<w:rPr><w:b/><w:color w:val="{accent}"/><w:sz w:val="{round((size + 0.6) * 2)}"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:jc w:val="both"/></w:pPr></w:style></w:styles>',
        "word/document.xml": f'<w:document {_W}><w:body>{"".join(body)}{page}</w:body></w:document>',
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, xml in files.items():
            archive.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), _HEAD + xml, zipfile.ZIP_DEFLATED)
    return out.getvalue()


# -- JSON Resume -------------------------------------------------------------------
def _iso(value: str) -> str:
    value = value.strip().lower()
    match = re.fullmatch(r"([a-z]{3})[a-z]*\.?\s+(\d{4})", value)
    if match and match.group(1) in MONTHS:
        return f"{match.group(2)}-{MONTHS.index(match.group(1)) + 1:02d}"
    return value if re.fullmatch(r"\d{4}(-\d{2}){0,2}", value) else ""


def _dates(duration: Any) -> Dict[str, str]:
    parts = re.split(r"\s*(?:–|—|\bto\b|\s-\s)\s*", plain(duration))
    start, end = _iso(parts[0]), _iso(parts[1]) if len(parts) > 1 else ""
    return {k: v for k, v in (("startDate", start), ("endDate", end)) if v}


def _readable(value: Any) -> str:
    match = re.match(r"(\d{4})(?:-(\d{2}))?", plain(value))
    if not match:
        return plain(value)
    month = int(match.group(2) or 0)
    return f"{MONTHS[month - 1].capitalize()} {match.group(1)}" if 1 <= month <= 12 else match.group(1)


def _drop_empty(value: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in value.items() if v}


def to_json_resume(resume: Dict[str, Any]) -> Dict[str, Any]:
    """The open JSON Resume format, which many other tools and themes read."""
    resume = visible(resume)
    info = resume.get("personal_info") or {}
    profiles = [{"network": name, "url": safe_url(info.get(key))} for key, name in (("linkedin", "LinkedIn"), ("github", "GitHub")) if safe_url(info.get(key))]
    basics = _drop_empty({
        "name": plain(info.get("name")), "label": plain(resume.get("headline")), "email": plain(info.get("email")), "phone": plain(info.get("phone")),
        "url": safe_url(info.get("website")), "summary": plain(resume.get("summary")), "location": _drop_empty({"city": plain(info.get("location"))}), "profiles": profiles,
    })
    other: Dict[str, List[Dict[str, Any]]] = {}
    for item in resume.get("other") or []:
        other.setdefault(plain(item.get("section")).lower(), []).append(item)
    known = {"languages", "publications", "interests"}
    data = {
        "$schema": "https://raw.githubusercontent.com/jsonresume/resume-schema/v1.0.0/schema.json",
        "basics": basics,
        "work": [_drop_empty({"name": plain(e.get("company")), "position": plain(e.get("role")), "location": plain(e.get("location")), **_dates(e.get("duration")),
                              "highlights": [plain(b) for b in e.get("bullets") or []]}) for e in resume.get("experiences") or []],
        "education": [_drop_empty({"institution": plain(e.get("institution")), "area": plain(e.get("degree")), "score": plain(e.get("gpa")), **_dates(e.get("duration"))}) for e in resume.get("education") or []],
        "projects": [_drop_empty({"name": plain(p.get("title")), "description": plain(p.get("context")), "highlights": [plain(b) for b in p.get("bullets") or []]}) for p in resume.get("projects") or []],
        "skills": [{"name": plain(s.get("category")), "keywords": [k.strip() for k in plain(s.get("entries")).split(",") if k.strip()]} for s in resume.get("skills") or []],
        "certificates": [_drop_empty({"name": plain(c.get("title")), "issuer": plain(c.get("details"))}) for c in resume.get("patents_certifications") or []],
        "awards": [_drop_empty({"title": plain(a.get("title")), "summary": plain(a.get("details"))}) for key in ("awards_medals", "pors_achievements") for a in resume.get(key) or []],
        "languages": [_drop_empty({"language": plain(i.get("title")), "fluency": plain(i.get("details"))}) for i in other.get("languages", [])],
        "publications": [_drop_empty({"name": plain(i.get("title")), "summary": plain(i.get("details"))}) for i in other.get("publications", [])],
        "interests": [_drop_empty({"name": plain(i.get("title")), "keywords": [plain(i["details"])] if plain(i.get("details")) else []}) for i in other.get("interests", [])],
        "volunteer": [_drop_empty({"organization": plain(i.get("title")), "position": plain(i.get("section")), "summary": plain(i.get("details"))}) for name, items in other.items() if name not in known for i in items],
    }
    return {k: v for k, v in data.items() if v}


def is_json_resume(data: Any) -> bool:
    return isinstance(data, dict) and isinstance(data.get("basics"), dict) and "personal_info" not in data


def from_json_resume(data: Dict[str, Any]) -> Dict[str, Any]:
    """A career vault made from a JSON Resume file."""
    def rows(key: str) -> List[Dict[str, Any]]:
        return [r for r in data.get(key) or [] if isinstance(r, dict)] if isinstance(data.get(key), list) else []

    def span(row: Dict[str, Any]) -> str:
        start, end = _readable(row.get("startDate")), _readable(row.get("endDate"))
        return f"{start} – {end or 'Present'}" if start else end

    def bullets(row: Dict[str, Any]) -> List[str]:
        found = [escape(plain(b)) for b in row.get("highlights") or [] if plain(b)]
        summary = plain(row.get("summary"))
        return found or ([escape(summary)] if summary else [])

    basics = data["basics"]
    location = basics.get("location") if isinstance(basics.get("location"), dict) else {}
    info = {"name": plain(basics.get("name")), "headline": plain(basics.get("label")), "email": plain(basics.get("email")), "phone": plain(basics.get("phone")),
            "website": plain(basics.get("url")), "summary": plain(basics.get("summary")), "location": ", ".join(filter(None, [plain(location.get("city")), plain(location.get("region"))]))}
    for profile in basics.get("profiles") or []:
        network = plain(profile.get("network")).lower() if isinstance(profile, dict) else ""
        if network in ("linkedin", "github"):
            info[network] = plain(profile.get("url"))
    others: List[Tuple[str, str, Optional[str]]] = [("Languages", plain(r.get("language")), plain(r.get("fluency"))) for r in rows("languages")]
    others += [("Publications", plain(r.get("name")), ", ".join(filter(None, [plain(r.get("publisher")), _readable(r.get("releaseDate"))]))) for r in rows("publications")]
    others += [("Volunteering", ", ".join(filter(None, [plain(r.get("position")), plain(r.get("organization"))])), plain(r.get("summary")) or "; ".join(map(plain, r.get("highlights") or []))) for r in rows("volunteer")]
    others += [("Interests", plain(r.get("name")), ", ".join(map(plain, r.get("keywords") or []))) for r in rows("interests")]
    return {
        "personal_info": info,
        "education": [{"institution": plain(e.get("institution")), "degree": " in ".join(filter(None, [plain(e.get("studyType")), plain(e.get("area"))])), "duration": span(e), "gpa": plain(e.get("score"))} for e in rows("education")],
        "coursework": {},
        "skills": {plain(s.get("name")) or "Skills": [plain(k) for k in s.get("keywords") or [] if plain(k)] or [plain(s.get("name"))] for s in rows("skills")},
        "experiences": [{"role": plain(w.get("position")), "company": plain(w.get("name") or w.get("company")), "duration": span(w), "location": plain(w.get("location")), "bullets": bullets(w)} for w in rows("work")],
        "projects": [{"title": plain(p.get("name")), "context": plain(p.get("description")), "github_url": plain(p.get("url")) if "github.com/" in plain(p.get("url")) else "", "bullets": bullets(p)} for p in rows("projects")],
        "patents_certifications": [{"type": "Certification", "title": plain(c.get("name")), "details": ", ".join(filter(None, [plain(c.get("issuer")), _readable(c.get("date"))]))} for c in rows("certificates")],
        "awards_medals": [{"title": plain(a.get("title")), "details": ", ".join(filter(None, [plain(a.get("awarder")), _readable(a.get("date")), plain(a.get("summary"))]))} for a in rows("awards")],
        "other": [{"section": section, "title": title, "details": details or ""} for section, title, details in others if title],
    }
