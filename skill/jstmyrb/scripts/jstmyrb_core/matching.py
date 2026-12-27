"""Find what a job asks for and rank vault entries against it (BM25)."""
import math
import re
from collections import Counter
from typing import Any, Callable, Dict, List, Optional

from .text import STOPWORDS, contains_term, plain, tokenize

# Skills worth looking for in a job description, grouped only for readability.
SKILL_TERMS = [
    # languages
    "python", "java", "javascript", "typescript", "c++", "c#", "c", "r", "go", "rust", "scala", "kotlin", "swift",
    "ruby", "php", "matlab", "sql", "bash", "html", "css", "solidity", "verilog", "vba",
    # web and backend
    "react", "angular", "vue", "next.js", "node.js", "express", "django", "flask", "fastapi", "spring boot", ".net",
    "graphql", "rest api", "grpc", "microservices", "distributed systems", "system design", "websockets", "tailwind",
    # data stores and streaming
    "postgresql", "mysql", "mongodb", "redis", "cassandra", "elasticsearch", "dynamodb", "sqlite", "kafka", "rabbitmq",
    "snowflake", "bigquery", "redshift", "databricks", "spark", "hadoop", "airflow", "dbt", "etl", "data warehouse",
    "data pipeline", "data modeling",
    # cloud and operations
    "aws", "azure", "google cloud", "docker", "kubernetes", "terraform", "ansible", "jenkins", "github actions",
    "ci/cd", "linux", "git", "prometheus", "grafana", "observability", "devops", "site reliability",
    # machine learning
    "machine learning", "deep learning", "pytorch", "tensorflow", "keras", "scikit-learn", "xgboost", "pandas", "numpy",
    "scipy", "natural language processing", "computer vision", "llm", "rag", "langchain", "langgraph", "transformers",
    "fine-tuning", "reinforcement learning", "recommendation systems", "mlops", "feature engineering", "opencv",
    # analytics
    "statistics", "a/b testing", "regression", "forecasting", "time series", "hypothesis testing", "data analysis",
    "data visualization", "tableau", "power bi", "looker", "excel", "experimentation",
    # finance and quantitative work
    "quantitative research", "econometrics", "stochastic", "derivatives", "options pricing", "risk management",
    "portfolio optimization", "garch", "cvar", "value at risk", "backtesting", "algorithmic trading",
    "financial modeling", "valuation", "dcf", "wacc", "m&a", "equity research", "accounting", "bloomberg",
    # product, design and business
    "product management", "product strategy", "roadmap", "user research", "agile", "scrum", "jira", "stakeholder management",
    "go-to-market", "figma", "wireframing", "prototyping", "design systems", "usability testing", "accessibility",
    "seo", "google analytics", "crm", "salesforce", "hubspot", "content strategy", "copywriting", "project management",
    "supply chain", "operations", "procurement", "lean", "six sigma",
    # engineering and science
    "chemical engineering", "process engineering", "process control", "process simulation", "aspen plus", "aspen hysys",
    "mass balance", "heat transfer", "thermodynamics", "catalysis", "reactor design", "refining", "cfd", "ansys",
    "solidworks", "autocad", "simulink", "gmp", "hplc", "embedded systems", "robotics", "ros", "plc", "iot", "fpga",
    # general practice
    "algorithms", "data structures", "object-oriented", "unit testing", "test automation", "selenium", "security",
    "cryptography", "networking", "technical writing", "code review", "mentoring", "leadership", "communication",
]


def extract_keywords(job_text: str, limit: int = 20) -> List[str]:
    """Skills named in the job text, most mentioned first, then frequent specific words."""
    text = plain(job_text)
    lowered = text.lower()
    found = []
    for position, term in enumerate(SKILL_TERMS):
        if contains_term(term, text):
            first = lowered.find(term)
            found.append((-max(1, lowered.count(term)), first if first >= 0 else len(lowered) + position, term))
    keywords = [term for _, _, term in sorted(found)]
    if len(keywords) < 6:
        # A field the list above does not cover: fall back to words the posting repeats.
        counts = Counter(w for w in re.findall(r"[a-z][a-z\-]{3,}", lowered) if w not in STOPWORDS)
        known = " ".join(keywords)
        keywords += [w for w, n in counts.most_common(12) if n >= 2 and w not in known]
    return keywords[:limit]


def item_text(item: Dict[str, Any]) -> str:
    parts = [item.get(k, "") for k in ("title", "role", "company", "context", "details", "type")]
    parts += [t for t in item.get("tags") or [] if isinstance(t, str)]
    seen = dict.fromkeys(b for b in item.get("bullets") or [] if isinstance(b, str))
    for tier in (item.get("points_tier") or {}).values():
        seen.update(dict.fromkeys(b for b in tier or [] if isinstance(b, str)))
    return " . ".join(plain(p) for p in [*parts, *seen] if p)


def rank(
    query: str,
    items: List[Dict[str, Any]],
    keywords: Optional[List[str]] = None,
    extractor: Callable[[Dict[str, Any]], str] = item_text,
) -> List[Dict[str, Any]]:
    """Order items by BM25 relevance plus a bonus per matched keyword.

    Each result is {"item", "score", "matched"}; ties keep the vault order.
    """
    k1, b = 1.5, 0.75
    texts = [extractor(item) for item in items]
    docs = [Counter(tokenize(text)) for text in texts]
    lengths = [sum(doc.values()) for doc in docs]
    average = (sum(lengths) / len(lengths) if lengths else 0) or 1.0
    frequency = Counter(term for doc in docs for term in doc)
    query_terms = Counter(tokenize(query))

    results = []
    for item, text, doc, length in zip(items, texts, docs, lengths):
        score = 0.0
        for term, asked in query_terms.items():
            hits = doc.get(term, 0)
            if hits:
                idf = math.log(1 + (len(items) - frequency[term] + 0.5) / (frequency[term] + 0.5))
                # A word repeated in the posting matters more, with diminishing returns.
                score += (1 + math.log(asked)) * idf * hits * (k1 + 1) / (hits + k1 * (1 - b + b * length / average))
        matched = [kw for kw in keywords or [] if contains_term(kw, text)]
        results.append({"item": item, "score": round(score + 1.5 * len(matched), 3), "matched": matched})
    return sorted(results, key=lambda r: -r["score"])
