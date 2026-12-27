"""Reads an existing resume or LinkedIn profile (pasted text, PDF or Word) into vault entries to review.

Free text has no fixed structure, so this makes a best effort and nothing is
saved until the person has looked at it.
"""
import html
import io
import re
import zipfile
from typing import Any, Dict, List, Optional
from xml.etree import ElementTree

from agent.skill_core import text

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_XML_BYTES = 20 * 1024 * 1024
MAX_PAGES = 12

HEADINGS = {
    "summary": "summary|about|about me|profile|professional summary|career summary|objective|career objective",
    "experiences": "experience|work experience|professional experience|employment|employment history|work history|internships|internship experience|experience and internships",
    "projects": "projects|personal projects|academic projects|key projects|selected projects|technical projects",
    "education": "education|academic background|education and training|academics",
    "skills": "skills|technical skills|top skills|key skills|core skills|core competencies|skills and tools|skills and interests|technologies",
    "coursework": "coursework|relevant coursework|relevant courses|courses",
    "patents_certifications": "certifications|licenses and certifications|certificates|patents and certifications|patents|courses and certifications",
    "awards_medals": "awards|honors|honours|honors awards|honors and awards|awards and honors|awards and achievements|achievements|scholarships",
    "pors_achievements": "leadership|leadership and achievements|positions of responsibility|leadership experience|extracurricular activities|activities|extracurriculars",
    "other:Languages": "languages",
    "other:Publications": "publications|research publications",
    "other:Volunteering": "volunteering|volunteer experience|volunteer work|volunteer",
    "other:Interests": "interests|hobbies|hobbies and interests",
    "skip": "contact|contact information|references|page",
}
_HEADING = {name: key for key, names in HEADINGS.items() for name in names.split("|")}
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_POINT = rf"(?:{_MONTH}\s*,?\s*['’]?\d{{2,4}}|\d{{1,2}}/\d{{4}}|(?:19|20)\d{{2}})"
DATES = re.compile(rf"\(?\b({_POINT}\s*(?:-|–|—|to)\s*(?:{_POINT}|present|current|now|ongoing)|{_MONTH}\s+(?:19|20)\d{{2}})\b\)?", re.IGNORECASE)
_BULLET = re.compile(r"^\s*[•●▪◦‣·*\-–—]\s+")
_TITLE_WORDS = re.compile(
    r"\b(intern|engineer|developer|manager|analyst|lead|head|director|assistant|associate|consultant|designer|scientist|researcher|officer|coordinator|"
    r"specialist|architect|administrator|trainee|fellow|teacher|tutor|professor|lecturer|founder|president|executive|representative|accountant|nurse|writer|editor|technician|supervisor|advisor)\b",
    re.IGNORECASE)
_DEGREE = re.compile(r"\b(b\.?\s?tech|m\.?\s?tech|b\.?\s?e\b|m\.?\s?e\b|b\.?\s?sc?\b|m\.?\s?sc?\b|b\.?\s?a\b|m\.?\s?a\b|bachelor|master|ph\.?\s?d|doctor|diploma|mba|associate of|minor in|major in)", re.IGNORECASE)
_GRADE = re.compile(r"\b(?:c?gpa|grade|percentage)\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:/\s*\d+(?:\.\d+)?|%)?)", re.IGNORECASE)
_LINKEDIN_NOISE = re.compile(r"^(?:page \d+ of \d+|show all .*|see (?:more|credential)|…see more|\d+ (?:followers|connections).*|full-time|part-time|contract|on-site|hybrid|remote|\d+ endorsements?|skills?:.*)$", re.IGNORECASE)


class ResumeImportError(ValueError):
    pass


# -- files -----------------------------------------------------------------------
def file_text(name: str, raw: bytes) -> str:
    if len(raw) > MAX_FILE_BYTES:
        raise ResumeImportError("That file is too large. Use one under 8 MB.")
    kind = name.lower().rsplit(".", 1)[-1]
    try:
        if raw.startswith(b"%PDF") or kind == "pdf":
            found = _pdf_text(raw)
        elif kind == "docx" or raw.startswith(b"PK"):
            found = _docx_text(raw)
        elif kind in ("txt", "md", "text"):
            found = raw.decode("utf-8-sig", errors="replace")
        else:
            raise ResumeImportError("Choose a PDF, a Word .docx file or a text file.")
    except ResumeImportError:
        raise
    except Exception as error:  # damaged files fail in many different ways inside the readers
        raise ResumeImportError("That file could not be read. Copy its text and paste it instead.") from error
    if len(found.strip()) < 30:
        raise ResumeImportError("No text was found in that file. If it is a scan, type or paste the text instead.")
    return found


def _pdf_text(raw: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ResumeImportError("That PDF has a password. Save a copy without one, or paste its text.")
    pages = reader.pages[:MAX_PAGES]
    simple = "\n".join(page.extract_text() or "" for page in pages)
    if re.search(r"Page 1 of \d", simple) and "linkedin.com/in/" in simple:
        return simple  # LinkedIn's own PDF has a side column, which must not be mixed into the main one
    return "\n".join(page.extract_text(extraction_mode="layout") or "" for page in pages) or simple


def _docx_text(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        info = archive.getinfo("word/document.xml")
        if info.file_size > MAX_XML_BYTES:
            raise ResumeImportError("That document is too large to read.")
        source = archive.read(info)
    if b"<!DOCTYPE" in source or b"<!ENTITY" in source:
        raise ResumeImportError("That document could not be read. Paste its text instead.")
    space = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines = []
    for paragraph in ElementTree.fromstring(source).iter(f"{space}p"):
        parts = [node.text or "" if node.tag == f"{space}t" else "\t" if node.tag == f"{space}tab" else "\n" for node in paragraph.iter() if node.tag in (f"{space}t", f"{space}tab", f"{space}br")]
        listed = paragraph.find(f"{space}pPr/{space}numPr") is not None or (paragraph.find(f"{space}pPr/{space}pStyle") is not None and "List" in (paragraph.find(f"{space}pPr/{space}pStyle").get(f"{space}val") or ""))
        lines.append(("• " if listed else "") + "".join(parts))
    return "\n".join(lines)


# -- text --------------------------------------------------------------------------
def _heading(line: str) -> Optional[str]:
    if len(line) > 45 or _BULLET.match(line):
        return None
    name = re.sub(r"[^a-z ]+", " ", line.lower().replace("&", " and "))
    return _HEADING.get(re.sub(r"\s+", " ", name).strip())


def _split_date(line: str) -> Any:
    match = DATES.search(line)
    if not match:
        return line, ""
    rest = (line[:match.start()] + "\t" + line[match.end():])
    rest = re.sub(r"[·•]?\s*\(?\d+\s*(?:yrs?|years?|mos?|months?)\b(?:\s*\d+\s*(?:mos?|months?))?\)?", "", rest, flags=re.IGNORECASE)
    return rest.strip(" \t|,·•-–—()"), re.sub(r"\s*(?:-|–|—|\bto\b)\s*", " – ", match.group(1), count=1)


def _columns(line: str) -> List[str]:
    return [p.strip(" |,·•") for p in re.split(r"\t+|\s{3,}|\s\|\s|\s·\s", line) if p.strip(" |,·•")]


def _entries(lines: List[str]) -> List[Dict[str, Any]]:
    """Group the lines of a section into entries: {"head": [lines], "date", "bullets"}."""
    entries: List[Dict[str, Any]] = []
    loose: List[str] = []  # lines that may belong to the next entry's heading

    def close() -> None:
        if loose and entries:
            entries[-1]["tail"] += loose
        loose.clear()

    for line in lines:
        if _BULLET.match(line):
            if loose:
                if entries and not entries[-1]["bullets"]:
                    close()  # a company or place under the dated line
                else:
                    entries.append({"head": loose[:], "date": "", "tail": [], "bullets": []})
                    loose.clear()
            if entries:
                entries[-1]["bullets"].append(_BULLET.sub("", line).strip())
            continue
        rest, date = _split_date(line)
        # A date inside a sentence is not the start of an entry.
        if date and len(rest) < 110:
            if rest and not (loose and len(rest) < 25 and re.search(r"·|,", rest)):
                close()
                entries.append({"head": [rest], "date": date, "tail": [], "bullets": []})
            else:
                head = loose[-2:]
                del loose[-2:]
                close()
                entries.append({"head": head or [rest], "date": date, "tail": [], "bullets": []})
        elif entries and entries[-1]["bullets"] and (line[:1].islower() or not re.search(r"[.!?%]$", entries[-1]["bullets"][-1]) and len(entries[-1]["bullets"][-1]) > 70):
            entries[-1]["bullets"][-1] += " " + line.strip()  # a wrapped bullet
        else:
            loose.append(line.strip())
    if loose and not entries:
        entries.append({"head": loose[:], "date": "", "tail": [], "bullets": []})
        loose.clear()
    close()
    return entries


def _sentences(lines: List[str]) -> List[str]:
    joined = " ".join(lines).strip()
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", joined) if len(s.strip()) > 20]


def _is_place(line: str) -> bool:
    return len(line) < 60 and not line.endswith(".") and bool(re.fullmatch(r"[^\d.]+,[^\d]+|remote|hybrid", line, re.IGNORECASE))


def _bullets(entry: Dict[str, Any], tail: List[str]) -> List[str]:
    return [html.escape(b, quote=False) for b in entry["bullets"] or _sentences(tail)][:6]


def _experience(entry: Dict[str, Any]) -> Dict[str, Any]:
    head = [part for line in entry["head"] for part in _columns(line)]
    tail = list(entry["tail"])
    if len(head) < 2 and tail and len(tail[0]) < 90 and not tail[0].endswith("."):
        head += _columns(tail.pop(0))
    if len(head) == 1 and re.search(r"\s(?:at|@)\s", head[0]):
        head = re.split(r"\s(?:at|@)\s", head[0], maxsplit=1)
    if len(head) == 1 and _TITLE_WORDS.search(head[0]):  # "Backend Engineer, Fabrikam"
        head = re.split(r",\s+|\s[–—-]\s", head[0], maxsplit=1)
    head = [h for h in head if not re.fullmatch(r"full-time|part-time|internship|contract|freelance|self-employed", h, re.IGNORECASE)]
    location = next((h for h in head[2:] if _is_place(h)), "")
    if not location and tail and _is_place(tail[0]):
        location = tail.pop(0)
    first, second = (head + ["", ""])[:2]
    if second and _TITLE_WORDS.search(second) and not _TITLE_WORDS.search(first):
        first, second = second, first  # company came first
    return {"role": first, "company": second, "duration": entry["date"], "location": location, "bullets": _bullets(entry, tail)}


def _education(entry: Dict[str, Any]) -> Dict[str, Any]:
    everything = [part for line in [*entry["head"], *entry["tail"], *entry["bullets"]] for part in _columns(line)]
    grade = _GRADE.search(" ".join(everything))
    clean = [_GRADE.sub("", p).strip(" ,;:|") for p in everything]
    degree = next((p for p in clean if _DEGREE.search(p)), "")
    school = next((p for p in clean if p and p != degree and re.search(r"universit|college|institut|school|academy|iit|nit|bits", p, re.IGNORECASE)), "") or next((p for p in clean if p and p != degree), "")
    if degree and not school and "," in degree:
        school, degree = (part.strip() for part in degree.split(",", 1))
    place = next((p for p in clean if p not in (degree, school) and _is_place(p)), "")
    return {"institution": school, "degree": degree, "duration": entry["date"], "gpa": grade.group(1).strip() if grade else "", "location": place}


def _groups(lines: List[str], fallback: str) -> Dict[str, List[str]]:
    groups: Dict[str, List[str]] = {}
    for line in lines:
        line = _BULLET.sub("", line).strip()
        name, colon, values = line.partition(":")
        if not colon or len(name) > 45:
            name, values = fallback, line
        parts = re.split(r"\s*[,;|•·]\s*(?![^()]*\))", values)
        groups.setdefault(name.strip(), []).extend(p.strip(" .") for p in parts if 1 <= len(p.strip(" .")) <= 60)
    return {k: list(dict.fromkeys(v)) for k, v in groups.items() if v}


def _titled(lines: List[str]) -> List[Dict[str, str]]:
    rows = []
    for line in lines:
        line = _BULLET.sub("", line).strip()
        title, _, details = next((line.partition(mark) for mark in (": ", " – ", " — ", " - ", " | ") if mark in line), (line, "", ""))
        if title:
            rows.append({"title": title.strip()[:160], "details": html.escape(details.strip(), quote=False)})
    return rows


def parse(source: str) -> Dict[str, Any]:
    """A partial vault found in the text."""
    lines = [re.sub(r"(?<=\S) {3,}", "\t", line.replace("\u00a0", " ").rstrip()) for line in source.replace("\r", "\n").split("\n")]
    lines = [line for line in lines if line.strip() and not _LINKEDIN_NOISE.match(line.strip())]
    sections: Dict[str, List[str]] = {"top": []}
    current = "top"
    for line in lines:
        found = _heading(line.strip())
        if found:
            current = found
            sections.setdefault(current, [])
        elif not sections[current] or sections[current][-1].strip() != line.strip():  # LinkedIn copies repeat lines
            sections[current].append(line)

    whole, info = "\n".join(lines), {}
    top = [line.strip() for line in sections["top"]]
    patterns = {"email": r"[\w.+-]+@[\w-]+\.[\w.-]*\w", "linkedin": r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w%-]+", "github": r"(?:https?://)?(?:www\.)?github\.com/[\w-]+"}
    for key, pattern in patterns.items():
        match = re.search(pattern, whole, re.IGNORECASE)
        if match:
            info[key] = match.group(0)
    phone = re.search(r"(?<![\w/])\+?\d[\d\s().-]{7,17}\d(?!\w)", "\n".join([*top, *sections.get("skip", [])]))
    if phone and not DATES.search(phone.group(0)):
        info["phone"] = phone.group(0).strip()
    name = next((line for line in top[:3] if 2 <= len(line.split()) <= 5 and re.fullmatch(r"[^\d@|:/]+", line)), "")
    if name:
        info["name"] = name.title() if name.isupper() else name
        after = top[top.index(name) + 1:]
        if after and len(after[0]) < 100 and not re.search(r"[@|]|https?:|\d{4}", after[0]) and not _is_place(after[0]):
            info["headline"] = after[0]
    if sections.get("summary"):
        info["summary"] = " ".join(line.strip() for line in sections["summary"])[:900]

    out: Dict[str, Any] = {"personal_info": info, "skills": {}, "coursework": {}, "education": [], "experiences": [], "projects": [],
                           "patents_certifications": [], "pors_achievements": [], "awards_medals": [], "other": []}
    out["experiences"] = [e for e in map(_experience, _entries(sections.get("experiences", []))) if e["role"] and (e["company"] or e["duration"])]
    for entry in out["experiences"]:
        entry["company"] = entry["company"] or "Company not found, please fill in"
    out["education"] = [e for e in map(_education, _entries(sections.get("education", []))) if e["institution"]]
    for entry in _entries(sections.get("projects", [])):
        parts = [p for line in entry["head"][:1] for p in re.split(r"\s[–—|]\s|\s-\s|\t+", line) if p.strip()]
        if parts:
            out["projects"].append({"title": parts[0].strip(), "context": ", ".join(p.strip() for p in parts[1:]), "bullets": _bullets(entry, [*entry["head"][1:], *entry["tail"]])})
    out["skills"] = _groups(sections.get("skills", []), "Skills")
    out["coursework"] = _groups(sections.get("coursework", []), "Coursework")
    for row in _titled(sections.get("patents_certifications", [])):
        kind, comma, rest = row["title"].partition(", ")
        named = bool(comma) and kind.lower() in ("certification", "patent", "certificate", "license")
        out["patents_certifications"].append({**row, "type": kind if named else "Certification", "title": rest if named else row["title"]})
    out["awards_medals"] = _titled(sections.get("awards_medals", []))
    out["pors_achievements"] = _titled(sections.get("pors_achievements", []))
    for key, rows in sections.items():
        if key.startswith("other:"):
            out["other"] += [{"section": key[6:], **row} for row in _titled(rows)]
    if not any(out[k] for k in out if k != "personal_info") and not info.get("summary"):
        raise ResumeImportError("No resume sections were found. The text needs headings such as Experience, Education or Skills on their own lines.")
    return out


# -- review --------------------------------------------------------------------------
def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.plain(value).lower())


def preview(found: Dict[str, Any], vault: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every entry found, marked "new" or "duplicate", for the person to accept or reject."""
    items: List[Dict[str, Any]] = []

    def add(section: str, label: str, detail: str, incoming: Dict[str, Any], known: bool, bullets: Optional[List[str]] = None) -> None:
        items.append({"key": f"{section}:{len(items)}", "section": section, "status": "duplicate" if known else "new", "label": label,
                      "detail": detail, "bullets": [text.plain(b) for b in bullets or []], "incoming": incoming, "changes": {}})

    for field, value in found["personal_info"].items():
        current = text.plain(vault["personal_info"].get(field))
        if value:
            add("personal_info", value, field, {"field": field, "value": value}, _key(current) == _key(value))
    identity = {"experiences": ("role", "company"), "education": ("institution",), "other": ("section", "title")}
    for section in ("experiences", "education", "projects", "patents_certifications", "awards_medals", "pors_achievements", "other"):
        fields = identity.get(section, ("title",))
        known = {tuple(_key(i.get(f)) for f in fields) for i in vault[section]}
        for item in found[section]:
            label = " at ".join(filter(None, (item.get("role"), item.get("company")))) if section == "experiences" else item.get("institution") or item.get("title")
            detail = " · ".join(filter(None, (item.get("section"), item.get("degree"), item.get("duration"), item.get("context"), item.get("location"), text.plain(item.get("details")))))
            add(section, label, detail, item, tuple(_key(item.get(f)) for f in fields) in known, item.get("bullets"))
    for kind in ("skills", "coursework"):
        have = {_key(v) for values in vault[kind].values() for v in values}
        for group, values in found[kind].items():
            fresh = [v for v in values if _key(v) not in have]
            add(kind, group, ", ".join(fresh or values), {"group": group, "entries": fresh}, not fresh)
    return items


def apply(manager: Any, items: List[Dict[str, Any]], accepted: List[str]) -> int:
    """Save the accepted entries through the profile manager, as one step in the history."""
    chosen = [i for i in items if i["key"] in set(accepted) and i["status"] != "duplicate"]
    if chosen:
        manager.add_many(chosen, "Imported from a resume")
    return len(chosen)
