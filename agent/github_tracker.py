"""Reads public GitHub repositories and turns one into a vault project, using only what GitHub reports."""
import html
import json
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List

from agent.categories import detect_category
from agent.strategist import Strategist

TAGS = {"ai_ml": ["ai_ml"], "ds": ["ai_ml"], "quant": ["quant", "finance"], "finance": ["finance"], "full_stack": ["full_stack"],
        "sde": ["full_stack", "sde"], "product": ["product"], "chemical": ["chemical"]}


class GitHubError(Exception):
    """A problem to show the person."""


def username_from(value: str) -> str:
    """'https://github.com/maya/' or '@maya' -> 'maya'. Raises GitHubError when there is no valid name."""
    name = re.sub(r"^(?:https?://)?(?:www\.)?github\.com/", "", (value or "").strip(), flags=re.IGNORECASE).strip("/@ ").split("/")[0]
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", name):
        raise GitHubError("Enter a GitHub username, or add your GitHub link under Your details.")
    return name


class GitHubTracker:
    def __init__(self, strategist: Strategist):
        self.strategist = strategist

    @staticmethod
    def _get(path: str) -> Any:
        request = urllib.request.Request(f"https://api.github.com/{path}", headers={"User-Agent": "jstMyRB", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise GitHubError("GitHub has no public account or repository with that name.") from None
            if error.code in (403, 429):
                raise GitHubError("GitHub's hourly limit for anonymous requests is used up. Try again in an hour.") from None
            raise GitHubError(f"GitHub returned an error (HTTP {error.code}).") from None
        except (OSError, ValueError):
            raise GitHubError("GitHub could not be reached. Check your connection.") from None

    @staticmethod
    def _tidy(repo: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "name": repo["name"], "url": repo["html_url"], "description": repo.get("description") or "", "language": repo.get("language") or "",
            "stars": repo.get("stargazers_count", 0), "topics": repo.get("topics") or [], "fork": bool(repo.get("fork")), "updated_at": (repo.get("updated_at") or "")[:10],
        }

    def fetch_repos(self, username: str) -> List[Dict[str, Any]]:
        repos = self._get(f"users/{username_from(username)}/repos?per_page=100&sort=updated")
        return sorted((self._tidy(r) for r in repos), key=lambda r: r["fork"])

    def fetch_repo(self, username: str, name: str) -> Dict[str, Any]:
        if not re.fullmatch(r"[\w.-]+", name):
            raise GitHubError("That is not a valid repository name.")
        return self._tidy(self._get(f"repos/{username_from(username)}/{name}"))

    def project_from_repo(self, repo: Dict[str, Any]) -> Dict[str, Any]:
        """Vault fields for a repository. Without a description there are no bullets: the person writes them."""
        name = re.sub(r"[-_]+", " ", repo["name"]).strip()
        title = name if any(c.isupper() for c in name) else name.title()
        facts = " ".join([name, repo["description"], *repo["topics"]])
        bullets = self.strategist.repo_bullets(repo["name"], repo["description"], repo["language"], repo["topics"])
        if not bullets and repo["description"]:
            language = f" in <b>{html.escape(repo['language'])}</b>" if repo["language"] else ""
            bullets = [f"Built {html.escape(title)}{language}: {html.escape(repo['description'].rstrip('.'))}."]
        return {"title": title, "context": f"GitHub: {repo['name']}", "github_url": repo["url"], "bullets": bullets, "tags": TAGS.get(detect_category(name, facts) or "", [])}
