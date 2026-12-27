"""Resume readiness score. The rules live in the skill core."""
from typing import Any, Dict, List, Optional

from agent.skill_core import ats


class ATSScorer:
    def score_resume(self, resume_data: Dict[str, Any], jd_keywords: Optional[List[str]] = None) -> Dict[str, Any]:
        return ats.score(resume_data, jd_keywords)


ats_scorer = ATSScorer()
