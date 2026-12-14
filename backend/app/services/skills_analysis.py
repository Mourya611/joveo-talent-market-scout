"""Skills extraction, alias normalization, and per-posting unique counting."""

from __future__ import annotations

import re
from typing import Literal

from app.schemas.job import JobPosting
from app.schemas.report import SkillFrequency, SkillsMetrics


# Canonical skill name -> (category, list of alias regex patterns)
SKILL_TAXONOMY: dict[str, tuple[Literal["technical", "soft"], list[str]]] = {
    "Python": ("technical", [r"\bpython\b", r"\bpy\b"]),
    "SQL": ("technical", [r"\bsql\b", r"\bt-sql\b", r"\bpl/sql\b"]),
    "PostgreSQL": ("technical", [r"\bpostgresql\b", r"\bpostgres\b", r"\bpsql\b"]),
    "MySQL": ("technical", [r"\bmysql\b"]),
    "MongoDB": ("technical", [r"\bmongodb\b", r"\bmongo\b"]),
    "Redis": ("technical", [r"\bredis\b"]),
    "Excel": ("technical", [r"\bexcel\b", r"\bmicrosoft excel\b", r"\bms excel\b"]),
    "Tableau": ("technical", [r"\btableau\b"]),
    "Power BI": ("technical", [r"\bpower\s*bi\b", r"\bpowerbi\b"]),
    "Looker": ("technical", [r"\blooker\b"]),
    "R": ("technical", [r"\br\s+programming\b", r"\brstudio\b", r"(?:^|[\s,/])r(?:[\s,/]|$)"]),
    "Pandas": ("technical", [r"\bpandas\b"]),
    "NumPy": ("technical", [r"\bnumpy\b"]),
    "Scikit-learn": ("technical", [r"\bscikit[- ]learn\b", r"\bsklearn\b"]),
    "PyTorch": ("technical", [r"\bpytorch\b"]),
    "TensorFlow": ("technical", [r"\btensorflow\b"]),
    "Machine Learning": ("technical", [r"\bmachine learning\b", r"\bml\b"]),
    "Deep Learning": ("technical", [r"\bdeep learning\b"]),
    "NLP": ("technical", [r"\bnlp\b", r"\bnatural language processing\b"]),
    "LLMs": ("technical", [r"\bllms?\b", r"\blarge language models?\b"]),
    "Generative AI": ("technical", [r"\bgen\s*ai\b", r"\bgenerative ai\b"]),
    "LangChain": ("technical", [r"\blangchain\b"]),
    "LangGraph": ("technical", [r"\blanggraph\b"]),
    "RAG": ("technical", [r"\brag\b", r"\bretrieval[- ]augmented generation\b"]),
    "FastAPI": ("technical", [r"\bfastapi\b"]),
    "Django": ("technical", [r"\bdjango\b"]),
    "Flask": ("technical", [r"\bflask\b"]),
    "JavaScript": ("technical", [r"\bjavascript\b", r"\bjs\b"]),
    "TypeScript": ("technical", [r"\btypescript\b"]),
    "React": ("technical", [r"\breact(?:\.js|js)?\b"]),
    "Node.js": ("technical", [r"\bnode(?:\.js|js)?\b"]),
    "Java": ("technical", [r"\bjava\b"]),
    "Go": ("technical", [r"\bgolang\b", r"\bgo\s+programming\b"]),
    "C++": ("technical", [r"\bc\+\+\b"]),
    "AWS": ("technical", [r"\baws\b", r"\bamazon web services\b"]),
    "Azure": ("technical", [r"\bazure\b", r"\bmicrosoft azure\b"]),
    "Google Cloud (GCP)": ("technical", [r"\bgcp\b", r"\bgoogle cloud\b"]),
    "Docker": ("technical", [r"\bdocker\b"]),
    "Kubernetes": ("technical", [r"\bkubernetes\b", r"\bk8s\b"]),
    "Terraform": ("technical", [r"\bterraform\b"]),
    "CI/CD": ("technical", [r"\bci\s*/\s*cd\b", r"\bgithub actions\b", r"\bjenkins\b"]),
    "Git": ("technical", [r"\bgit\b", r"\bgithub\b", r"\bgitlab\b"]),
    "Apache Spark": ("technical", [r"\bspark\b", r"\bpyspark\b", r"\bapache spark\b"]),
    "Airflow": ("technical", [r"\bairflow\b", r"\bapache airflow\b"]),
    "Snowflake": ("technical", [r"\bsnowflake\b"]),
    "Databricks": ("technical", [r"\bdatabricks\b"]),
    "ETL / Data Pipelines": ("technical", [r"\betl\b", r"\belt\b", r"\bdata pipelines?\b"]),
    "Statistics": ("technical", [r"\bstatistics\b", r"\bstatistical analysis\b", r"\bhypothesis testing\b"]),
    "A/B Testing": ("technical", [r"\ba/b testing\b", r"\bab testing\b", r"\bexperimentation\b"]),
    "REST APIs": ("technical", [r"\brest(?:ful)?\s*apis?\b", r"\bgraphql\b"]),
    "Microservices": ("technical", [r"\bmicroservices?\b"]),
    "Data Visualization": ("technical", [r"\bdata visualization\b", r"\bdashboards?\b"]),
    # Soft skills
    "Communication": ("soft", [r"\bcommunication\b"]),
    "Stakeholder Management": ("soft", [r"\bstakeholder(?:s)?\s+(?:management|communication|collaboration)\b"]),
    "Problem Solving": ("soft", [r"\bproblem[- ]solving\b", r"\banalytical thinking\b"]),
    "Collaboration": ("soft", [r"\bcollaboration\b", r"\bcross[- ]functional\b", r"\bteamwork\b"]),
    "Agile / Scrum": ("soft", [r"\bagile\b", r"\bscrum\b"]),
    "Leadership / Mentorship": ("soft", [r"\bmentorship\b", r"\bmentoring\b", r"\bpeople management\b"]),
}

# Direct lowercase alias lookup for normalizing LLM-extracted skill names
ALIAS_TO_CANONICAL: dict[str, tuple[str, Literal["technical", "soft"]]] = {
    "postgres": ("PostgreSQL", "technical"),
    "postgresql": ("PostgreSQL", "technical"),
    "psql": ("PostgreSQL", "technical"),
    "k8s": ("Kubernetes", "technical"),
    "kubernetes": ("Kubernetes", "technical"),
    "js": ("JavaScript", "technical"),
    "javascript": ("JavaScript", "technical"),
    "ts": ("TypeScript", "technical"),
    "typescript": ("TypeScript", "technical"),
    "reactjs": ("React", "technical"),
    "react.js": ("React", "technical"),
    "react": ("React", "technical"),
    "nodejs": ("Node.js", "technical"),
    "node.js": ("Node.js", "technical"),
    "node": ("Node.js", "technical"),
    "powerbi": ("Power BI", "technical"),
    "power bi": ("Power BI", "technical"),
    "ms excel": ("Excel", "technical"),
    "microsoft excel": ("Excel", "technical"),
    "excel": ("Excel", "technical"),
    "sklearn": ("Scikit-learn", "technical"),
    "scikit-learn": ("Scikit-learn", "technical"),
    "scikit learn": ("Scikit-learn", "technical"),
    "ml": ("Machine Learning", "technical"),
    "machine learning": ("Machine Learning", "technical"),
    "dl": ("Deep Learning", "technical"),
    "deep learning": ("Deep Learning", "technical"),
    "genai": ("Generative AI", "technical"),
    "gen ai": ("Generative AI", "technical"),
    "generative ai": ("Generative AI", "technical"),
    "llm": ("LLMs", "technical"),
    "llms": ("LLMs", "technical"),
    "large language models": ("LLMs", "technical"),
    "gcp": ("Google Cloud (GCP)", "technical"),
    "google cloud": ("Google Cloud (GCP)", "technical"),
    "google cloud platform": ("Google Cloud (GCP)", "technical"),
    "amazon web services": ("AWS", "technical"),
    "aws": ("AWS", "technical"),
    "pyspark": ("Apache Spark", "technical"),
    "spark": ("Apache Spark", "technical"),
    "apache spark": ("Apache Spark", "technical"),
    "golang": ("Go", "technical"),
    "ci/cd": ("CI/CD", "technical"),
    "cicd": ("CI/CD", "technical"),
    "etl": ("ETL / Data Pipelines", "technical"),
    "data pipelines": ("ETL / Data Pipelines", "technical"),
    "rest api": ("REST APIs", "technical"),
    "rest apis": ("REST APIs", "technical"),
    "restful apis": ("REST APIs", "technical"),
    "nlp": ("NLP", "technical"),
    "natural language processing": ("NLP", "technical"),
    "rag": ("RAG", "technical"),
    "a/b testing": ("A/B Testing", "technical"),
    "ab testing": ("A/B Testing", "technical"),
    "agile": ("Agile / Scrum", "soft"),
    "scrum": ("Agile / Scrum", "soft"),
    "communication": ("Communication", "soft"),
    "communication skills": ("Communication", "soft"),
    "stakeholder management": ("Stakeholder Management", "soft"),
    "problem solving": ("Problem Solving", "soft"),
    "problem-solving": ("Problem Solving", "soft"),
    "collaboration": ("Collaboration", "soft"),
    "cross-functional collaboration": ("Collaboration", "soft"),
}


def normalize_skill_name(raw_skill: str) -> tuple[str, Literal["technical", "soft"]]:
    """Normalize a raw or LLM-extracted skill name using the canonical alias dictionary."""
    cleaned = re.sub(r"\s+", " ", (raw_skill or "").strip())
    key = cleaned.lower()
    if key in ALIAS_TO_CANONICAL:
        return ALIAS_TO_CANONICAL[key]

    for canonical, (cat, _) in SKILL_TAXONOMY.items():
        if canonical.lower() == key:
            return canonical, cat

    # Heuristic soft-skill check for unmapped LLM-discovered skills
    if any(word in key for word in ("communication", "leadership", "team", "stakeholder", "problem", "mentor")):
        return cleaned.title(), "soft"
    return cleaned, "technical"


def extract_skills_from_posting(posting: JobPosting) -> dict[str, Literal["technical", "soft"]]:
    """Deterministically extract canonical skills from one posting (each counted once)."""
    text = f"{posting.title}\n{posting.description}".lower()
    found: dict[str, Literal["technical", "soft"]] = {}

    for canonical, (category, patterns) in SKILL_TAXONOMY.items():
        for pattern in patterns:
            if re.search(pattern, text, flags=re.IGNORECASE):
                found[canonical] = category
                break

    return found


def aggregate_skills_metrics(
    postings: list[JobPosting],
    llm_batch_skills: dict[str, list[str]] | None = None,
) -> SkillsMetrics:
    """Aggregate canonical skills across postings, guaranteeing max 1 count per skill per posting.

    Combines deterministic pattern matching with any LLM-extracted per-posting skills.
    """
    if not postings:
        return SkillsMetrics()

    llm_batch_skills = llm_batch_skills or {}
    skill_to_postings: dict[str, set[str]] = {}
    skill_categories: dict[str, Literal["technical", "soft"]] = {}
    postings_with_any_skill: set[str] = set()

    for posting in postings:
        posting_skills = extract_skills_from_posting(posting)

        # Merge LLM-discovered skills for this specific posting ID
        for raw_skill in llm_batch_skills.get(posting.id, []):
            if not raw_skill or len(raw_skill.strip()) < 2:
                continue
            canonical, cat = normalize_skill_name(raw_skill)
            if canonical not in posting_skills:
                posting_skills[canonical] = cat

        if posting_skills:
            postings_with_any_skill.add(posting.id)

        for canonical, cat in posting_skills.items():
            skill_categories[canonical] = cat
            skill_to_postings.setdefault(canonical, set()).add(posting.id)

    total = len(postings)
    frequencies = [
        SkillFrequency(
            skill=skill,
            category=skill_categories[skill],
            count=len(pid_set),
            percentage=round((len(pid_set) / total) * 100, 1),
        )
        for skill, pid_set in skill_to_postings.items()
    ]
    frequencies.sort(key=lambda item: (-item.count, item.skill))

    tech_skills = [s for s in frequencies if s.category == "technical"][:15]
    soft_skills = [s for s in frequencies if s.category == "soft"][:10]

    return SkillsMetrics(
        total_postings_analyzed=total,
        total_postings_with_skills=len(postings_with_any_skill),
        top_technical_skills=tech_skills,
        top_soft_skills=soft_skills,
        all_skills=frequencies[:30],
    )
