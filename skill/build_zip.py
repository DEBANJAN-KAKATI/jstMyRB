"""Check the skill against the marketplace's upload rules and pack it: python skill/build_zip.py

Writes skill/release/jstmyrb-VERSION.zip with one top-level folder, jstmyrb/.
"""
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "jstmyrb"
SOURCE = os.path.join(HERE, NAME)
MAX_FILES, MAX_BYTES = 100, 5 * 1024 * 1024
ALLOWED = {".md", ".txt", ".py", ".json"}
NEEDED = ("SKILL.md", "README.md", "LICENSE.txt")
SECRET = re.compile(r"sk-[A-Za-z0-9]{20,}|AIza[\w-]{30,}|gh[pousr]_\w{30,}|github_pat_\w{30,}|BEGIN [A-Z ]*PRIVATE KEY")


def frontmatter(text: str) -> dict:
    """The simple 'key: value' and '- item' YAML that SKILL.md uses."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        return {}
    fields, key = {}, ""
    for line in match.group(1).splitlines():
        if line.startswith("  - "):
            fields[key] = [*(fields[key] or []), line[4:].strip()]
        else:
            key, _, value = line.partition(":")
            fields[key] = value.strip()
    return fields


def collect() -> dict:
    files = {}
    for folder, folders, names in os.walk(SOURCE):
        folders[:] = sorted(f for f in folders if f != "__pycache__")
        for name in sorted(names):
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                files[os.path.relpath(path, SOURCE).replace(os.sep, "/")] = handle.read()
    return files


def check(files: dict) -> list:
    problems = [f"{name} is missing" for name in NEEDED if name not in files]
    if len(files) > MAX_FILES:
        problems.append(f"{len(files)} files; the limit is {MAX_FILES}")
    if sum(map(len, files.values())) > MAX_BYTES:
        problems.append("larger than 5 MB")
    texts = {}
    for name, data in files.items():
        if os.path.splitext(name)[1] not in ALLOWED:
            problems.append(f"{name}: only text files are accepted")
        try:
            texts[name] = data.decode("utf-8").replace("\r\n", "\n")
        except UnicodeDecodeError:
            problems.append(f"{name} is not UTF-8 text")
            continue
        if SECRET.search(texts[name]):
            problems.append(f"{name} contains something that looks like a key")

    fields = frontmatter(texts.get("SKILL.md", ""))
    if fields.get("name") != NAME:
        problems.append(f"SKILL.md: name must be {NAME}, like the folder")
    if not 1 <= len(fields.get("description") or "") <= 1024:
        problems.append("SKILL.md: description must have 1 to 1024 characters")
    if len(fields.get("summary") or "") > 300:
        problems.append("SKILL.md: summary is longer than 300 characters")
    for key, limit in (("tags", 10), ("keywords", 10), ("use_cases", 8)):
        if len(fields.get(key) or []) > limit:
            problems.append(f"SKILL.md: more than {limit} {key}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", fields.get("version") or ""):
        problems.append("SKILL.md: version must look like 1.0.0")
    if texts.get("SKILL.md", "").count("\n") > 500:
        problems.append("SKILL.md is longer than 500 lines")
    for link in set(re.findall(r"`((?:references|examples|assets|scripts)/[\w./-]+)`", "".join(texts.values()))):
        if link not in files:
            problems.append(f"{link} is mentioned but not included")
    return problems


def build(folder: str = os.path.join(HERE, "release")) -> str:
    files = collect()
    problems = check(files)
    if problems:
        raise SystemExit("Not packed:\n  - " + "\n  - ".join(problems))
    version = frontmatter(files["SKILL.md"].decode("utf-8").replace("\r\n", "\n"))["version"]
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, f"{NAME}-{version}.zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            # A fixed date, so the same content always gives the same zip.
            entry = zipfile.ZipInfo(f"{NAME}/{name}", (2026, 1, 1, 0, 0, 0))
            entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            archive.writestr(entry, data)
    print(f"{target}\n{len(files)} files, {os.path.getsize(target) / 1024:.0f} KB. All upload checks passed.")
    return target


if __name__ == "__main__":
    build(*sys.argv[1:2])
