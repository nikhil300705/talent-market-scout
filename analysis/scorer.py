
"""Deterministic, evidence-based talent market analysis."""

from collections import Counter, defaultdict
from datetime import date
from statistics import median
import re
from typing import Any, Dict, List, Optional

from schemas.talent import (
    DemandAnalysis,
    CompensationAnalysis,
    SkillsAnalysis,
    SkillInsight,
    EmployerAnalysis,
    EmployerInsight,
    Evidence,
)


SKILL_CATEGORIES = {
    "Python": "Programming",
    "Java": "Programming",
    "JavaScript": "Programming",
    "TypeScript": "Programming",
    "C++": "Programming",
    "C#": "Programming",
    "Go": "Programming",
    "SQL": "Database",
    "PostgreSQL": "Database",
    "MySQL": "Database",
    "MongoDB": "Database",
    "React": "Frontend",
    "Angular": "Frontend",
    "Vue": "Frontend",
    "HTML": "Frontend",
    "CSS": "Frontend",
    "Node.js": "Backend",
    "Django": "Backend",
    "FastAPI": "Backend",
    "Flask": "Backend",
    "Spring Boot": "Backend",
    "AWS": "Cloud",
    "Azure": "Cloud",
    "GCP": "Cloud",
    "Docker": "DevOps",
    "Kubernetes": "DevOps",
    "Terraform": "DevOps",
    "Jenkins": "DevOps",
    "Git": "Tools",
    "Linux": "Tools",
    "Machine Learning": "AI",
    "Deep Learning": "AI",
    "TensorFlow": "AI",
    "PyTorch": "AI",
    "Generative AI": "AI",
    "LLM": "AI",
    "LangChain": "AI",
    "Power BI": "Analytics",
    "Tableau": "Analytics",
    "Excel": "Analytics",
}


def _text(value: Any) -> str:
    """Convert optional values safely to searchable text."""
    return str(value or "").strip()


ROLE_LABEL_ENDINGS = {
    "developer", "engineer", "programmer", "analyst", "scientist",
    "architect", "administrator", "manager", "consultant", "designer",
    "specialist", "technician", "tester", "intern", "recruiter",
    "executive", "officer", "coordinator",
}

SKILL_ALIASES = {
    "ms excel": "Excel",
    "microsoft excel": "Excel",
    "excel 365": "Excel",
    "js": "JavaScript",
    "ts": "TypeScript",
}

SKILL_LOOKUP = {name.casefold(): name for name in SKILL_CATEGORIES}


def _is_role_label(value: Any) -> bool:
    """Exclude job titles accidentally supplied by providers as skill tags."""
    normalized = " ".join(re.sub(r"[^a-z0-9+#.-]", " ", _text(value).casefold()).split())
    tokens = normalized.replace("-", " ").split()
    return bool(tokens) and tokens[-1] in ROLE_LABEL_ENDINGS


def _canonical_skill(value: Any) -> Optional[str]:
    """Normalize common skill aliases while retaining unknown genuine tags."""
    skill = _text(value)
    if not skill or _is_role_label(skill):
        return None

    normalized = " ".join(skill.casefold().split())
    if normalized in SKILL_ALIASES:
        return SKILL_ALIASES[normalized]
    return SKILL_LOOKUP.get(normalized, skill)


def _extract_skills(job: Dict[str, Any]) -> set:
    """Extract real skill tags and recognized technologies from a posting."""
    found = set()
    raw_skills = job.get("required_skills") or []
    if isinstance(raw_skills, str):
        raw_skills = re.split(r"[,;|]", raw_skills)
    if not isinstance(raw_skills, (list, tuple, set)):
        raw_skills = []

    for raw_skill in raw_skills:
        skill = _canonical_skill(raw_skill)
        if skill:
            found.add(skill)

    description = _text(job.get("description"))
    title = _text(job.get("title"))
    searchable = f"{title} {description}".casefold()

    for skill in SKILL_CATEGORIES:
        pattern = r"(?<![a-z0-9])" + re.escape(skill.casefold()) + r"(?![a-z0-9])"
        if re.search(pattern, searchable):
            found.add(skill)

    return found


def _confidence(sample_size: int) -> str:
    if sample_size >= 50:
        return "High"
    if sample_size >= 15:
        return "Medium"
    return "Low"


def analyze_market(
    jobs: List[Dict[str, Any]],
    target_role: str = "Not specified",
    target_location: str = "Not specified",
) -> Dict[str, Any]:
    """
    Analyze collected job postings.

    All numerical findings are calculated from the supplied dataset.
    Missing salary information is never estimated.
    """

    valid_jobs = [
        job for job in jobs
        if isinstance(job, dict)
        and _text(job.get("title"))
        and _text(job.get("company"))
    ]

    total = len(valid_jobs)
    confidence = _confidence(total)

    # 1. Hiring demand
    if total == 0:
        demand_level = "Insufficient Data"
    elif total < 10:
        demand_level = "Low"
    elif total < 30:
        demand_level = "Moderate"
    elif total < 75:
        demand_level = "High"
    else:
        demand_level = "Very High"

    sources = sorted({
        _text(job.get("source"))
        for job in valid_jobs
        if _text(job.get("source"))
    })

    demand_findings = [
        f"Analyzed {total} unique job postings.",
        f"Observed demand classification: {demand_level}.",
    ]

    if total < 15:
        demand_findings.append(
            "The sample is small. Treat demand conclusions as preliminary."
        )

    demand = DemandAnalysis(
        demand_level=demand_level,
        total_postings=total,
        key_findings=demand_findings,
        evidence=[
            Evidence(
                claim=f"{total} job postings matched the search criteria.",
                source=", ".join(sources) if sources else "Collected job dataset",
                sample_size=total,
                explanation=(
                    "This is the collected sample, not a complete count "
                    "of all vacancies in the target market."
                ),
            )
        ],
        confidence=confidence,
    )

    # 2. Compensation analysis
    salary_groups = defaultdict(list)

    for job in valid_jobs:
        low = job.get("salary_min")
        high = job.get("salary_max")

        try:
            low = float(low) if low is not None else None
            high = float(high) if high is not None else None
        except (TypeError, ValueError):
            continue

        if low is None and high is None:
            continue

        if low is not None and high is not None:
            salary_value = (low + high) / 2
        else:
            salary_value = low if low is not None else high

        if salary_value is None or salary_value < 0:
            continue

        currency = _text(job.get("salary_currency")).upper() or "Unspecified"
        period = _text(job.get("salary_period")).lower() or "Unspecified"

        salary_groups[(currency, period)].append(salary_value)

    # Do not combine currencies or salary periods.
    if len(salary_groups) == 1:
        (currency, period), salaries = next(iter(salary_groups.items()))
        minimum_salary = min(salaries)
        median_salary = median(salaries)
        maximum_salary = max(salaries)
        salary_findings = [
            f"Salary figures are based on {len(salaries)} postings.",
            f"Currency: {currency}; reported period: {period}.",
        ]
    elif len(salary_groups) > 1:
        currency = None
        period = None
        minimum_salary = None
        median_salary = None
        maximum_salary = None
        salary_findings = [
            "Multiple currencies or salary periods were found.",
            "A combined salary range would be misleading, so no aggregate is reported.",
        ]
    else:
        currency = None
        period = None
        minimum_salary = None
        median_salary = None
        maximum_salary = None
        salary_findings = [
            "No usable salary figures were available in the collected postings."
        ]

    compensation = CompensationAnalysis(
        currency=currency,
        salary_period=period,
        postings_with_salary=sum(len(v) for v in salary_groups.values()),
        minimum_salary=minimum_salary,
        median_salary=median_salary,
        maximum_salary=maximum_salary,
        key_findings=salary_findings,
        confidence=_confidence(
            sum(len(v) for v in salary_groups.values())
        ),
    )

    # 3. Skills analysis
    skill_counts = Counter()
    skill_job_counts = Counter()

    for job in valid_jobs:
        job_skills = _extract_skills(job)
        skill_counts.update(job_skills)
        skill_job_counts.update(job_skills)

    top_skills = []

    for skill, count in skill_job_counts.most_common(15):
        percentage = round((count / total) * 100, 2) if total else 0

        top_skills.append(
            SkillInsight(
                skill=skill,
                posting_count=count,
                percentage=percentage,
                category=SKILL_CATEGORIES.get(skill, "Other"),
            )
        )

    skills_findings = (
        [
            f"{len(skill_job_counts)} distinct skills were identified.",
            "Skill percentages represent the share of collected postings mentioning each skill.",
        ]
        if total
        else ["No skills could be analyzed because no valid postings were collected."]
    )

    skills = SkillsAnalysis(
        top_skills=top_skills,
        emerging_skills=[],
        key_findings=skills_findings,
        confidence=confidence,
    )

    # 4. Employer analysis
    employer_jobs = defaultdict(list)

    for job in valid_jobs:
        company = _text(job.get("company"))
        employer_jobs[company].append(job)

    employers = []

    for company, company_jobs in sorted(
        employer_jobs.items(),
        key=lambda item: (-len(item[1]), item[0].lower()),
    )[:15]:
        locations = sorted({
            _text(job.get("location"))
            for job in company_jobs
            if _text(job.get("location"))
        })

        titles = sorted({
            _text(job.get("title"))
            for job in company_jobs
            if _text(job.get("title"))
        })

        employers.append(
            EmployerInsight(
                company=company,
                posting_count=len(company_jobs),
                locations=locations,
                job_titles=titles[:10],
            )
        )

    employer_analysis = EmployerAnalysis(
        employers=employers,
        key_findings=[
            f"{len(employer_jobs)} distinct employers appeared in the dataset."
        ] if total else ["No employer data is available."],
        confidence=confidence,
    )

    return {
        "target_role": target_role,
        "target_location": target_location,
        "analysis_date": date.today().isoformat(),
        "total_jobs_analyzed": total,
        "data_sources": sources,
        "demand": demand.model_dump(),
        "compensation": compensation.model_dump(),
        "skills": skills.model_dump(),
        "employers": employer_analysis.model_dump(),
        "limitations": [
            "Findings describe only the collected job postings.",
            "The dataset may not represent the complete target market.",
            "Salary values are not estimated when missing.",
            "Emerging skill trends require historical comparison data.",
        ],
    }
