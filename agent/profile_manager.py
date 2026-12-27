"""Reads and changes the career vault."""
import os
import re
import threading
import uuid
from typing import Any, Dict, List, Optional

from agent.db import db
from agent.skill_core import exports, planner, text, vault
from path_utils import get_bundle_dir, get_writable_dir

STORE_PATH = os.path.join(get_writable_dir("data"), "profile_store.json")
SAMPLE_PATH = os.path.join(get_bundle_dir(), "skill", "jstmyrb", "examples", "sample-vault.json")

# What each list section stores, the field it cannot do without, and its id prefix.
SECTIONS: Dict[str, Dict[str, Any]] = {
    "education": {"fields": ("institution", "degree", "duration", "gpa", "location"), "required": ("institution",), "prefix": "edu"},
    "experiences": {"fields": ("role", "company", "duration", "location"), "required": ("role", "company"), "prefix": "exp", "bullets": True},
    "projects": {"fields": ("title", "context", "github_url"), "required": ("title",), "prefix": "proj", "bullets": True},
    "patents_certifications": {"fields": ("type", "title", "details", "url", "date"), "required": ("title",), "prefix": "cert"},
    "pors_achievements": {"fields": ("title", "details", "url", "date"), "required": ("title",), "prefix": "ach"},
    "awards_medals": {"fields": ("title", "details", "url", "date"), "required": ("title",), "prefix": "award"},
    # The person's own sections. "section" is the heading, such as Languages or Publications.
    "other": {"fields": ("section", "title", "details", "url", "date"), "required": ("section", "title"), "prefix": "item"},
}
GROUPS = ("skills", "coursework")
INFO_FIELDS = ("name", "email", "phone", "linkedin", "github", "website", "location", "headline", "summary")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _entries(values: List[Any]) -> List[str]:
    return list(dict.fromkeys(v for v in (text.plain(x) for x in values) if v))


class ProfileManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        stored = db.load_profile()
        source = stored or self._first_vault()
        self.data = self._normalise(source)
        if self.data != stored:
            self.save("Updated the vault format" if stored else "Created")

    @staticmethod
    def _first_vault() -> Dict[str, Any]:
        """An existing profile_store.json, or the fictional sample for a new install."""
        if os.path.exists(STORE_PATH):
            try:
                data = vault.load_json(STORE_PATH)
                if data:
                    vault.ensure_shape(data)
                    return data
            except vault.VaultError as error:
                os.replace(STORE_PATH, STORE_PATH + ".broken")
                print(f"profile_store.json could not be used ({error}). It was kept as profile_store.json.broken.")
        return {**vault.load_json(SAMPLE_PATH), "_meta": {"sample": True}}

    @staticmethod
    def _normalise(data: Dict[str, Any]) -> Dict[str, Any]:
        data = vault.ensure_shape(data)
        for section, spec in SECTIONS.items():
            for item in data[section]:
                item.setdefault("id", new_id(spec["prefix"]))
                if spec.get("bullets"):
                    item["points_tier"] = vault.tiers_for(item)
                    item["selected_tier"] = str(item.get("selected_tier")) if str(item.get("selected_tier")) in ("1", "2", "3") else "2"
                    item["bullets"] = item.get("bullets") or item["points_tier"]["3"]
        return data

    def save(self, reason: str = "Edited") -> None:
        db.save_profile(self.data, reason)
        try:  # a readable copy next to the database
            vault.save_json(STORE_PATH, self.data)
        except OSError as error:
            print(f"Could not write {STORE_PATH}: {error}")

    def get_all(self) -> Dict[str, Any]:
        return self.data

    def is_sample(self) -> bool:
        return bool((self.data.get("_meta") or {}).get("sample")) or vault.looks_like_placeholder(self.data["personal_info"].get("name"))

    # -- whole vault --------------------------------------------------------
    def import_profile(self, new_data: Any, reason: str = "Imported a vault") -> None:
        """Replace the vault with a vault or a JSON Resume file. Raises VaultError, changing nothing, if it is neither."""
        if isinstance(new_data, dict) and isinstance(new_data.get("vault"), dict):  # a full backup
            new_data = new_data["vault"]
        data = self._normalise(exports.from_json_resume(new_data) if exports.is_json_resume(new_data) else new_data)
        if not any(data[key] for key in ("personal_info", "skills", *SECTIONS)):
            raise vault.VaultError("This file has no resume sections, so nothing was imported.")
        with self._lock:
            self.data = data
            self.save(reason)

    def start_blank(self) -> None:
        with self._lock:
            self.data = self._normalise({"personal_info": {key: "" for key in INFO_FIELDS}})
            self.save("Started a new vault")

    def restore(self, version_id: int) -> bool:
        previous = db.get_version(version_id)
        if previous is None:
            return False
        with self._lock:
            self.data = self._normalise(previous)
            self.save("Restored an earlier version")
        return True

    # -- contact details ------------------------------------------------------
    def update_personal_info(self, info: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self.data["personal_info"].update({k: text.plain(v) for k, v in info.items() if k in INFO_FIELDS})
            self._not_sample()
            self.save("Edited contact details")
        return self.data["personal_info"]

    def _not_sample(self) -> None:
        if isinstance(self.data.get("_meta"), dict):
            self.data["_meta"].pop("sample", None)

    # -- skills and coursework --------------------------------------------------
    def _group_key(self, kind: str, name: str) -> Optional[str]:
        def key(value: str) -> str:
            return re.sub(r"[\s_]+", " ", value).strip().lower()
        return next((k for k in self.data[kind] if key(k) == key(name)), None)

    def save_group(self, kind: str, name: str, entries: List[Any], old_name: str = "") -> str:
        """Create or replace a group. With old_name, rename it in place."""
        name = text.plain(name)
        if not name:
            raise ValueError("Give the group a name.")
        with self._lock:
            old = self._group_key(kind, old_name) if old_name else None
            same = self._group_key(kind, name)
            if same and old_name and same != old:
                raise ValueError(f'There is already a group called "{name}".')
            if old and planner.label(old) == name:
                target = old  # only the label was sent back: keep a key such as "web_tools"
            else:
                target = same if same and not old else name
            groups = self.data[kind]
            if old:
                self.data[kind] = {(target if k == old else k): (_entries(entries) if k == old else v) for k, v in groups.items()}
            else:
                groups[target] = _entries(entries)
            self.save(f"Edited {kind}")
        return target

    def delete_group(self, kind: str, name: str) -> bool:
        with self._lock:
            key = self._group_key(kind, name)
            if key is None:
                return False
            del self.data[kind][key]
            self.save(f"Deleted a {kind} group")
        return True

    # -- list sections ------------------------------------------------------------
    @staticmethod
    def _clean(section: str, values: Dict[str, Any]) -> Dict[str, Any]:
        spec = SECTIONS[section]
        out: Dict[str, Any] = {k: text.plain(values[k]) for k in spec["fields"] if k in values}
        if "tags" in values:
            out["tags"] = _entries(values["tags"] or [])
        if values.get("visibility") in ("public", "private"):
            out["visibility"] = values["visibility"]
        if spec.get("bullets") and ("bullets" in values or "points_tier" in values):
            bullets = [b.strip() for b in values.get("bullets") or [] if text.plain(b)]
            tiers = vault.tiers_for({"bullets": bullets, "points_tier": values.get("points_tier")})
            out.update(points_tier=tiers, bullets=bullets or tiers["3"])
        return out

    def _check(self, section: str, item: Dict[str, Any]) -> None:
        missing = [f for f in SECTIONS[section]["required"] if not text.plain(item.get(f))]
        if missing:
            raise ValueError(f"Fill in: {', '.join(missing)}.")

    def add_item(self, section: str, values: Dict[str, Any], extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        item = {"id": new_id(SECTIONS[section]["prefix"]), **self._clean(section, values), **(extra or {})}
        self._check(section, item)
        if SECTIONS[section].get("bullets"):
            item.setdefault("points_tier", vault.tiers_for(item))
            item.setdefault("bullets", [])
            item.setdefault("selected_tier", "2")
            item.setdefault("tags", [])
        with self._lock:
            self.data[section].insert(0, item)
            self.save(f"Added to {section.replace('_', ' ')}")
        return item

    def add_many(self, items: List[Dict[str, Any]], reason: str) -> None:
        """Add reviewed import entries in one step, so one undo takes them all back."""
        with self._lock:
            position: Dict[str, int] = {}
            for entry in items:
                section, values = entry["section"], entry["incoming"]
                if section == "personal_info":
                    self.data[section][values["field"]] = text.plain(values["value"])
                elif section in GROUPS:
                    key = self._group_key(section, values["group"]) or values["group"]
                    self.data[section][key] = _entries([*self.data[section].get(key, []), *values["entries"]])
                else:
                    item = {"id": new_id(SECTIONS[section]["prefix"]), **self._clean(section, values)}
                    if SECTIONS[section].get("bullets"):
                        item.update(selected_tier="2", tags=[])
                    self.data[section].insert(position.get(section, 0), item)  # keep the order of the document
                    position[section] = position.get(section, 0) + 1
            self._not_sample()
            self.save(reason)

    def update_item(self, section: str, item_id: str, values: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            item = next((i for i in self.data[section] if i["id"] == item_id), None)
            if item is None:
                return None
            changes = self._clean(section, values)
            self._check(section, {**item, **changes})
            if "bullets" in changes and item.get("bullets_source") == "template":
                item["bullets_source"] = "manual"  # edited by hand, so the portfolio export may include it
            item.update(changes)
            self.save(f"Edited {section.replace('_', ' ')}")
        return item

    def replace_bullet(self, section: str, item_id: str, old: str, new: str) -> Optional[Dict[str, Any]]:
        """Swap one bullet everywhere it appears in an entry."""
        item = next((i for i in self.data[section] if i["id"] == item_id), None)
        if item is None or not text.plain(new) or not any(old in tier for tier in item["points_tier"].values()):
            return None

        def swap(bullets: List[str]) -> List[str]:
            return [new.strip() if b == old else b for b in bullets]

        tiers = {key: swap(tier) for key, tier in item["points_tier"].items()}
        return self.update_item(section, item_id, {"points_tier": tiers, "bullets": swap(item["bullets"])})

    def delete_item(self, section: str, item_id: str) -> bool:
        with self._lock:
            kept = [i for i in self.data[section] if i["id"] != item_id]
            if len(kept) == len(self.data[section]):
                return False
            self.data[section] = kept
            self.save(f"Deleted from {section.replace('_', ' ')}")
        return True
