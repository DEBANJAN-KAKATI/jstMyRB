"""The career vault: one JSON file holding everything the person has done."""
import copy
import json
import os
import re
from typing import Any, Dict, List, Tuple

from .text import plain, slug

LIST_SECTIONS = ("education", "experiences", "projects", "patents_certifications", "pors_achievements", "awards_medals", "other")
DICT_SECTIONS = ("personal_info", "skills", "coursework")
# "other" holds the person's own sections: {"section": "Languages", "title": "Spanish", "details": "Fluent"}.
PLACEHOLDER = re.compile(
    r"^(your (?:full )?name|your\.email@|city, (?:state|country)|university / institute|project title|"
    r"job title|company name|degree, field|start\s*[–-]\s*end)|yourprofile|yourusername|@example\.(?:com|org)$",
    re.IGNORECASE,
)


class VaultError(Exception):
    """A problem the person can fix, shown without a traceback."""


def load_json(path: str) -> Any:
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise VaultError(f"File not found: {path}") from None
    except json.JSONDecodeError as error:
        raise VaultError(f"{path} is not valid JSON (line {error.lineno}, column {error.colno}: {error.msg})") from None
    except (OSError, UnicodeDecodeError) as error:
        raise VaultError(f"Could not read {path}: {error}") from None


def save_json(path: str, data: Any) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def _clean_bullets(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    return [b.strip() for b in value or [] if isinstance(b, str) and plain(b)]


def tiers_for(item: Dict[str, Any]) -> Dict[str, List[str]]:
    """The 1, 2 and 3 bullet versions of an item, filling gaps from its other bullets."""
    stored = item.get("points_tier") if isinstance(item.get("points_tier"), dict) else {}
    cleaned = {str(key): _clean_bullets(value) for key, value in stored.items()}
    longest = max([_clean_bullets(item.get("bullets")), *cleaned.values()], key=len)
    return {str(n): (cleaned.get(str(n)) or longest)[:n] for n in (1, 2, 3)}


def ensure_shape(data: Any) -> Dict[str, Any]:
    """Return a copy with every section present and every entry carrying a unique id.

    Only fills gaps: existing values and unknown keys are kept as they are.
    """
    if not isinstance(data, dict):
        raise VaultError("The vault must be a JSON object with sections such as personal_info, experiences and projects.")
    out = copy.deepcopy(data)
    for key in DICT_SECTIONS:
        if out.get(key) is None:
            out[key] = {}
        if not isinstance(out[key], dict):
            raise VaultError(f'"{key}" must be an object, not {type(out[key]).__name__}.')
    for key in LIST_SECTIONS:
        if out.get(key) is None:
            out[key] = []
        if not isinstance(out[key], list) or not all(isinstance(item, dict) for item in out[key]):
            raise VaultError(f'"{key}" must be a list of objects.')
    for key in ("skills", "coursework"):
        for name, entries in out[key].items():
            if isinstance(entries, str):
                out[key][name] = [part.strip() for part in entries.split(",") if part.strip()]
            elif not isinstance(entries, list):
                raise VaultError(f'"{key}.{name}" must be a list of strings.')
    for key, prefix in (("experiences", "exp"), ("projects", "proj")):
        used = {str(item["id"]) for item in out[key] if item.get("id")}
        for item in out[key]:
            if not item.get("id"):
                label = f"{item.get('role', '')} {item.get('company', '')}" if key == "experiences" else item.get("title", "")
                base = candidate = f"{prefix}_{slug(label)}"
                counter = 2
                while candidate in used:
                    candidate, counter = f"{base}_{counter}", counter + 1
                item["id"] = candidate
                used.add(candidate)
    return out


def looks_like_placeholder(value: Any) -> bool:
    return bool(PLACEHOLDER.search(plain(value)))


def validate(data: Any) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings). Errors stop a build; warnings are advice."""
    try:
        vault = ensure_shape(data)
    except VaultError as error:
        return [str(error)], []
    errors: List[str] = []
    warnings: List[str] = []

    info = vault["personal_info"]
    if not plain(info.get("name")):
        errors.append("personal_info.name is missing.")
    for field in ("name", "email", "phone", "linkedin", "github"):
        value = plain(info.get(field))
        if value and looks_like_placeholder(value):
            (errors if field == "name" else warnings).append(f'personal_info.{field} still has the template text "{value}".')
        elif not value and field in ("email", "phone"):
            warnings.append(f"personal_info.{field} is empty; recruiters need a way to reply.")

    if not vault["experiences"] and not vault["projects"]:
        errors.append("Add at least one experience or project.")
    if not vault["education"]:
        warnings.append("education is empty.")
    if not vault["skills"]:
        warnings.append("skills is empty.")

    seen: Dict[str, str] = {}
    for section, fields in (("experiences", ("role", "company", "duration")), ("projects", ("title",))):
        for index, item in enumerate(vault[section]):
            where = f"{section}[{index}]"
            for field in fields:
                value = plain(item.get(field))
                if not value:
                    (warnings if field == "duration" else errors).append(f"{where}.{field} is missing.")
                elif looks_like_placeholder(value):
                    warnings.append(f'{where}.{field} still has the template text "{value}".')
            if not tiers_for(item)["3"]:
                warnings.append(f"{where} has no bullets.")
            if str(item["id"]) in seen:
                errors.append(f'{where} reuses the id "{item["id"]}" from {seen[str(item["id"])]}.')
            seen[str(item["id"])] = where
    for index, item in enumerate(vault["education"]):
        for field in ("institution", "degree"):
            if not plain(item.get(field)):
                warnings.append(f"education[{index}].{field} is missing.")
    return errors, warnings
