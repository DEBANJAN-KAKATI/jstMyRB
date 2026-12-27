"""BM25 ranking of vault items against a query. The implementation lives in the skill core."""
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent.skill_core import matching


class LocalSemanticEngine:
    def rank_items(
        self,
        query: str,
        items: List[Dict[str, Any]],
        text_extractor: Optional[Callable[[Dict[str, Any]], str]] = None,
        top_k: int = 5,
        keywords: Optional[List[str]] = None,
    ) -> List[Tuple[Dict[str, Any], float]]:
        ranked = matching.rank(query, items, keywords, text_extractor or matching.item_text)
        return [(entry["item"], entry["score"]) for entry in ranked[:top_k]]


semantic_engine = LocalSemanticEngine()
