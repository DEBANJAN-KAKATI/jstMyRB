"""XYZ bullet checks, plus an optional AI rewrite that may not add new figures."""
from typing import Any, Dict

from agent.llm_router import router
from agent.skill_core import critic, text


class BulletCritic:
    def critique_bullet(self, bullet_text: str) -> Dict[str, Any]:
        return critic.critique(bullet_text)

    def ai_improve_bullet(self, bullet_text: str, role_context: str = "") -> Dict[str, Any]:
        """Return {"improved", "message"}; `improved` is empty when no usable rewrite was produced."""
        if not router.is_available():
            return {"improved": "", "message": "Add an AI provider in Settings to get a suggested rewrite."}
        prompt = f"""Rewrite this resume bullet in the XYZ pattern: did X, as measured by Y, by doing Z.

Target role: {role_context or 'not given'}
Bullet: {bullet_text}

Rules:
1. Start with a past-tense action verb.
2. Use only facts and figures that are in the bullet. Never add a number, tool or result. If there is no figure, do not add one.
3. Put <b> tags around the key figures and tools. Use no other markup.
4. Keep it under 240 characters.
5. Return only the rewritten bullet, without quotation marks."""
        improved = (router.generate_text(prompt=prompt, purpose="bullet_polishing") or "").strip().strip('"').strip()
        if not improved:
            return {"improved": "", "message": f"The AI provider did not answer. {router.last_error}".strip()}
        invented = text.new_numbers(improved, [bullet_text])
        if invented:
            return {"improved": "", "message": f"The suggestion was discarded because it added figures you did not give: {', '.join(invented)}."}
        return {"improved": improved, "message": ""}


bullet_critic = BulletCritic()
