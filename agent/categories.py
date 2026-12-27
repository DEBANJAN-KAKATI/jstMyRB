"""Role categories: which words point to a role, and which vault groups suit it."""
import re
from typing import Dict, Optional

from agent.skill_core import text

CATEGORY_CONFIGS = {
    "general": {
        "title": "General",
        "keywords": [],
        "coursework_keys": [],
        "skill_categories": [],
        "primary_tags": [],
        "preferred_projects": [],
        "preferred_experiences": []
    },
    "quant": {
        "title": "Quantitative Researcher & Financial Risk",
        "keywords": ["quant", "risk", "econometrics", "garch", "cvar", "portfolio", "stochastic", "time-series", "valuation", "math", "trading", "finance"],
        "coursework_keys": ["quantitative", "finance"],
        "skill_categories": ["programming", "quant_methods", "data_systems"],
        "primary_tags": ["quant", "finance"],
        "preferred_projects": ["proj_systemic_risk", "proj_bitslens", "proj_paints_valuation", "proj_powergrid_corp", "proj_ice_melting"],
        "preferred_experiences": ["exp_intellipaat", "exp_pieds"]
    },
    "ai_ml": {
        "title": "Artificial Intelligence & Machine Learning Engineer",
        "keywords": ["ai", "ml", "deep learning", "nlp", "rag", "transformer", "computer vision", "cnn", "gnn", "grad-cam", "pytorch", "tensorflow", "langgraph"],
        "coursework_keys": ["computing_ai", "quantitative"],
        "skill_categories": ["programming", "ai_ml", "frameworks_web", "data_systems"],
        "primary_tags": ["ai_ml"],
        "preferred_projects": ["proj_advanced_rag", "proj_xai_retinopathy", "proj_freewind_aqi", "proj_bitslens", "proj_ice_melting"],
        "preferred_experiences": ["exp_intellipaat", "exp_shell"]
    },
    "sde": {
        "title": "Software Development Engineer (SDE) & Systems",
        "keywords": ["sde", "software", "algorithms", "full stack", "react", "fastapi", "docker", "web", "api", "node.js", "electron", "microservices", "sql", "git"],
        "coursework_keys": ["computing_ai", "quantitative"],
        "skill_categories": ["programming", "frameworks_web", "data_systems"],
        "primary_tags": ["full_stack", "sde"],
        "preferred_projects": ["proj_shell_hte", "proj_advanced_rag", "proj_jstpdf", "proj_bitslens"],
        "preferred_experiences": ["exp_shell", "exp_intellipaat"]
    },
    "full_stack": {
        "title": "Full Stack Developer & Systems Engineer",
        "keywords": ["full stack", "react", "fastapi", "docker", "web", "api", "node.js", "electron", "frontend", "backend", "microservices", "sql"],
        "coursework_keys": ["computing_ai", "quantitative"],
        "skill_categories": ["programming", "frameworks_web", "data_systems"],
        "primary_tags": ["full_stack"],
        "preferred_projects": ["proj_shell_hte", "proj_advanced_rag", "proj_jstpdf", "proj_bitslens", "proj_kalpana_dashboard"],
        "preferred_experiences": ["exp_shell", "exp_intellipaat"]
    },
    "ds": {
        "title": "Data Scientist & Analytics Specialist",
        "keywords": ["data science", "analytics", "statistics", "pandas", "numpy", "sql", "regression", "hypothesis", "power bi", "tableau", "forecasting"],
        "coursework_keys": ["quantitative", "computing_ai"],
        "skill_categories": ["programming", "data_systems", "ai_ml"],
        "primary_tags": ["ai_ml", "quant"],
        "preferred_projects": ["proj_bitslens", "proj_kalpana_dashboard", "proj_freewind_aqi", "proj_ice_melting"],
        "preferred_experiences": ["exp_intellipaat", "exp_pieds"]
    },
    "product": {
        "title": "Product Management & Operations Lead",
        "keywords": ["product", "roadmap", "analytics", "operations", "stakeholder", "kpi", "growth", "agile", "venture", "market", "startup", "dashboard"],
        "coursework_keys": ["business_operations", "quantitative"],
        "skill_categories": ["programming", "data_systems", "frameworks_web"],
        "primary_tags": ["product"],
        "preferred_projects": ["proj_shell_hte", "proj_kalpana_dashboard", "proj_freewind_aqi", "proj_xai_retinopathy"],
        "preferred_experiences": ["exp_pieds", "exp_intellipaat", "exp_shell"]
    },
    "finance": {
        "title": "Corporate Finance, Investment & Valuation Analyst",
        "keywords": ["corporate finance", "valuation", "dcf", "wacc", "3-statement", "capm", "m&a", "equity", "financial modelling", "accounting", "venture capital"],
        "coursework_keys": ["finance", "business_operations"],
        "skill_categories": ["programming", "quant_methods", "data_systems"],
        "primary_tags": ["finance", "quant"],
        "preferred_projects": ["proj_paints_valuation", "proj_powergrid_corp", "proj_systemic_risk", "proj_bitslens"],
        "preferred_experiences": ["exp_pieds", "exp_intellipaat"]
    },
    "chemical": {
        "title": "Chemical Engineering, Energy & Catalysis Specialist",
        "keywords": ["chemical", "catalysis", "reactor", "hte", "gc", "dha", "mass balance", "thermodynamics", "refining", "energy", "process control", "patent"],
        "coursework_keys": ["chemical_process", "quantitative"],
        "skill_categories": ["chemical_engineering", "programming", "data_systems"],
        "primary_tags": ["chemical"],
        "preferred_projects": ["proj_shell_hte", "proj_ice_melting", "proj_algae_manthan", "proj_freewind_aqi"],
        "preferred_experiences": ["exp_shell", "exp_intellipaat"]
    }
}

# Words people type for a role, mapped to a category.
ALIASES: Dict[str, str] = {
    "ai": "ai_ml", "ml": "ai_ml", "aiml": "ai_ml", "ai ml": "ai_ml", "machine learning": "ai_ml", "artificial intelligence": "ai_ml",
    "quantitative": "quant", "trading": "quant", "risk": "quant",
    "software": "sde", "software engineer": "sde", "backend": "sde", "systems": "sde", "developer": "sde",
    "fullstack": "full_stack", "full stack": "full_stack", "frontend": "full_stack", "web": "full_stack",
    "data science": "ds", "data scientist": "ds", "data analyst": "ds", "analytics": "ds", "data": "ds",
    "product manager": "product", "pm": "product", "operations": "product",
    "investment": "finance", "banking": "finance", "valuation": "finance",
    "chemistry": "chemical", "process": "chemical", "energy": "chemical",
}


def resolve_category(value: str) -> Optional[str]:
    """Turn a category key or free text ("ai", "Data Science") into a known category."""
    cleaned = re.sub(r"[^a-z]+", " ", (value or "").lower()).strip()
    if not cleaned:
        return None
    key = cleaned.replace(" ", "_")
    return key if key in CATEGORY_CONFIGS else ALIASES.get(cleaned) or detect_category(value)


def detect_category(role: str, job_text: str = "") -> Optional[str]:
    """Best category for a role title and job text, or None when nothing points anywhere."""
    lowered = re.sub(r"[^a-z]+", " ", (role or "").lower())
    scores = {key: 0 for key in CATEGORY_CONFIGS}
    for phrase, key in ALIASES.items():
        if re.search(rf"\b{phrase}\b", lowered):
            scores[key] += 3 * len(phrase.split())
    for key, config in CATEGORY_CONFIGS.items():
        for word in config["keywords"]:
            if text.contains_term(word, role):
                scores[key] += 5
            elif text.contains_term(word, job_text):
                scores[key] += 2
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] >= 2 else None
