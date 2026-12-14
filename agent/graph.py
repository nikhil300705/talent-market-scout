"""LangGraph workflow for the Talent Market Scout."""

import logging
import uuid
from datetime import date
from typing import Any, Dict, List

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agent.state import ScoutState
from analysis.scorer import analyze_market
from schemas.talent import MarketBrief
from tools.job_search import search_jobs

logger = logging.getLogger(__name__)

MAX_RETRIES = 1
INITIAL_SEARCH_PAGES = 1
MAX_SEARCH_PAGES = 3
DEFAULT_TARGET_JOB_COUNT = 20


def _deduplicate(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deduplicate normalized jobs using URL, ID, or stable fallback fields."""
    unique: Dict[str, Dict[str, Any]] = {}
    for job in jobs:
        if not isinstance(job, dict):
            continue
        source_url = job.get("source_url")
        if source_url:
            key = str(source_url).strip().lower()
        elif job.get("id"):
            key = f"{job.get('source', '')}|{job.get('id')}".lower()
        else:
            key = "|".join(
                str(job.get(field, "")).strip().lower()
                for field in ("title", "company", "location")
            )
        if key.strip("|") and key not in unique:
            unique[key] = job
    return list(unique.values())


# -----------------------------------------------------------------------------
# 1. Request validation and clarification
# -----------------------------------------------------------------------------

GENERIC_ROLE_NAMES = {
    "developer",
    "developers",
    "software developer",
    "software developers",
    "engineer",
    "software engineer",
    "programmer",
    "programmers",
    "coder",
    "it professional",
    "it jobs",
    "tech professional",
    "technology professional",
    "technology jobs",
    "developer jobs",
    "software jobs",
    "engineering jobs",
}


def build_clarification_questions(request: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return only the questions needed to make a hiring request actionable.

    A known specialization such as Python Developer or Frontend Developer is
    accepted as clear. Broad role labels such as Developer or Software
    Engineer trigger a role clarification. An omitted location also triggers
    a question; users can answer ``Any`` when they want a global search.
    """
    request = request or {}
    role = str(
        request.get("target_role") or request.get("role") or ""
    ).strip()
    location = str(
        request.get("target_location") or request.get("location") or ""
    ).strip()

    questions: List[Dict[str, Any]] = []
    normalized_role = " ".join(role.casefold().split())

    if not normalized_role:
        questions.append({
            "field": "target_role",
            "question": "Which job role should I research?",
            "placeholder": "e.g. Python Developer, Frontend Developer, Data Analyst",
            "required": True,
        })
    elif normalized_role in GENERIC_ROLE_NAMES:
        questions.append({
            "field": "target_role",
            "question": "Which developer or engineering specialization are you targeting?",
            "placeholder": "e.g. Backend Developer, Frontend Developer, Full Stack Developer",
            "required": True,
        })

    if not location:
        questions.append({
            "field": "target_location",
            "question": "Which country, city, or region should I search in? Enter 'Any' for all locations.",
            "placeholder": "e.g. India, Hyderabad, Germany, Any",
            "required": False,
        })

    return questions


def validate_request(state: ScoutState) -> Dict[str, Any]:
    """Validate the request and route unclear inputs to human clarification."""
    request = state.get("request", {}) or {}
    role = str(request.get("target_role") or request.get("role") or "").strip()
    location = str(
        request.get("target_location") or request.get("location") or ""
    ).strip()
    clarification_completed = bool(state.get("clarification_completed", False))

    # Ask once before planning. After the user responds, trust the explicit
    # answer and validate the required role without repeatedly interrupting.
    questions = (
        [] if clarification_completed
        else build_clarification_questions({
            **request,
            "target_role": role,
            "target_location": location,
        })
    )
    if questions:
        return {
            "request": {**request, "target_role": role, "target_location": location},
            "is_request_clear": False,
            "clarification_questions": questions,
            "run_status": "needs_clarification",
            "run_id": state.get("run_id") or str(uuid.uuid4()),
            "errors": [],
            "warnings": list(state.get("warnings", []) or []),
        }

    if not role:
        return {
            "is_request_clear": False,
            "run_status": "failed",
            "errors": ["A target job role is required. Please provide a role and run the analysis again."],
            "warnings": list(state.get("warnings", []) or []),
        }

    normalized_request = {
        **request,
        "target_role": role,
        "target_location": location or "Any",
    }
    target_count = request.get("target_job_count", DEFAULT_TARGET_JOB_COUNT)
    try:
        target_count = max(1, min(int(target_count), 200))
    except (TypeError, ValueError):
        target_count = DEFAULT_TARGET_JOB_COUNT

    return {
        "request": normalized_request,
        "is_request_clear": True,
        "clarification_questions": [],
        "errors": [],
        "warnings": list(state.get("warnings", []) or []),
        "run_status": "running",
        "run_id": state.get("run_id") or str(uuid.uuid4()),
        "retry_count": 0,
        "max_retries": MAX_RETRIES,
        "target_job_count": target_count,
        "jobs": [],
        "related_jobs": [],
        "raw_jobs_count": 0,
        "unique_jobs_count": 0,
        "direct_jobs_count": 0,
        "related_jobs_count": 0,
        "data_sources": [],
        "provider_errors": [],
        "coverage_notes": [],
        "result_status": "not_started",
    }


def clarify_request(state: ScoutState) -> Dict[str, Any]:
    """Pause for the user's answers and merge them into the hiring request."""
    questions = state.get("clarification_questions", []) or []
    prompt = {
        "type": "request_clarification",
        "message": "I need a little more detail before searching for jobs.",
        "questions": questions,
        "current_request": state.get("request", {}) or {},
    }
    answers = interrupt(prompt)

    if isinstance(answers, str):
        answers = {"target_role": answers}
    if not isinstance(answers, dict):
        answers = {}

    request = dict(state.get("request", {}) or {})
    normalized_answers: Dict[str, Any] = {}

    for field in ("target_role", "target_location"):
        if field not in answers:
            continue
        value = str(answers.get(field, "") or "").strip()
        if field == "target_location" and not value:
            value = "Any"
        if value:
            request[field] = value
            normalized_answers[field] = value

    previous_answers = dict(state.get("clarification_answers", {}) or {})
    previous_answers.update(normalized_answers)
    previous_questions = list(state.get("questions_asked", []) or [])
    previous_questions.extend(questions)

    return {
        "request": request,
        "clarification_answers": previous_answers,
        "questions_asked": previous_questions,
        "clarification_completed": True,
        "clarification_questions": [],
        "is_request_clear": False,
        "errors": [],
        "run_status": "running",
    }


# -----------------------------------------------------------------------------
# 2. Search planning
# -----------------------------------------------------------------------------

def create_search_plan(state: ScoutState) -> Dict[str, Any]:
    """Create a broader, role-aware search plan without weakening match rules."""
    request = state.get("request", {}) or {}
    role = str(request.get("target_role", "")).strip()
    location = str(request.get("target_location", "") or "").strip()
    skills = request.get("skills", [])
    if not isinstance(skills, list):
        skills = []

    normalized_role = role.casefold()
    queries: List[str] = [role] if role else []

    # Add targeted variants for Python roles. Every variant retains the
    # Python keyword so generic software-development listings are not
    # deliberately introduced as Python searches.
    if "python" in normalized_role:
        python_queries = [
            "Python Developer",
            "Python Backend Developer",
            "Python Software Engineer",
            "Python Backend Engineer",
            "Python Django Developer",
            "Python FastAPI Developer",
        ]
        queries.extend(python_queries)

    # Include user-provided skills as a separate query when available.
    clean_skills = [str(skill).strip() for skill in skills if str(skill).strip()]
    if clean_skills:
        skills_query = f"{role} {' '.join(clean_skills[:5])}".strip()
        if skills_query and skills_query not in queries:
            queries.append(skills_query)

    # Preserve order while removing case-insensitive duplicates.
    deduplicated_queries: List[str] = []
    seen_queries = set()
    for query in queries:
        normalized_query = query.casefold()
        if normalized_query and normalized_query not in seen_queries:
            seen_queries.add(normalized_query)
            deduplicated_queries.append(query)

    plan = {
        "target_role": role,
        "target_location": location,
        "skills": clean_skills,
        "queries": deduplicated_queries,
        "max_pages": INITIAL_SEARCH_PAGES,
        "limit": state.get("target_job_count", DEFAULT_TARGET_JOB_COUNT),
        "experience_level": request.get("experience_level", "Any"),
    }

    return {
        "search_plan": plan,
        "search_queries": deduplicated_queries,
        "search_plan_approved": False,
        "run_status": "awaiting_approval",
    }


# -----------------------------------------------------------------------------
# 3. Human approval
# -----------------------------------------------------------------------------

def approve_search_plan(state: ScoutState) -> Dict[str, Any]:
    decision = interrupt({
        "type": "search_plan_approval",
        "message": "Please review and approve the job search plan.",
        "search_plan": state.get("search_plan", {}),
        "options": ["approve", "reject"],
    })

    if isinstance(decision, str):
        approved = decision.strip().lower() == "approve"
    elif isinstance(decision, dict):
        approved = decision.get("approved") is True
    else:
        approved = False

    if not approved:
        return {
            "search_plan_approved": False,
            "run_status": "cancelled",
            "warnings": ["Search plan was not approved by the user."],
        }

    return {
        "search_plan_approved": True,
        "run_status": "running",
    }


# -----------------------------------------------------------------------------
# 4. Job collection
# -----------------------------------------------------------------------------

def collect_jobs(state: ScoutState) -> Dict[str, Any]:
    if not state.get("search_plan_approved"):
        return {
            "jobs": [],
            "related_jobs": [],
            "result_status": "not_approved",
            "errors": ["Search plan has not been approved."],
        }

    plan = state.get("search_plan", {})
    direct_results: List[Dict[str, Any]] = []
    related_results: List[Dict[str, Any]] = []
    sources: List[str] = []
    provider_errors: List[str] = []
    coverage_notes: List[str] = []
    raw_count = 0
    unique_count = 0

    for query in plan.get("queries", []):
        try:
            result = search_jobs.invoke({
                "query": query,
                "location": plan.get("target_location", ""),
                "max_pages": plan.get("max_pages", INITIAL_SEARCH_PAGES),
                "limit": plan.get("limit", DEFAULT_TARGET_JOB_COUNT),
            })
            raw_count += int(result.get("raw_jobs_count", 0) or 0)
            unique_count += int(result.get("unique_jobs_count", 0) or 0)

            direct_results.extend(result.get("jobs", []) or [])
            related_results.extend(result.get("related_jobs", []) or [])

            for source in result.get("sources", []) or []:
                if source and source not in sources:
                    sources.append(source)

            for note in (result.get("coverage_note"), result.get("salary_data_note")):
                if note and note not in coverage_notes:
                    coverage_notes.append(note)

            for error in result.get("provider_errors", []) or []:
                if error not in provider_errors:
                    provider_errors.append(error)

        except Exception as exc:
            logger.exception("Job search failed for query %r", query)
            provider_errors.append(f"{query}: {exc}")

    direct_jobs = _deduplicate(direct_results)
    related_jobs = _deduplicate(related_results)

    # When a specific experience level is selected, include only postings
    # whose advertised experience range overlaps that band. Unknown ranges
    # are excluded from a specific band rather than guessed as entry-level.
    experience_level = str(plan.get("experience_level") or "Any").strip().lower()
    if experience_level not in ("", "any", "all", "not specified"):
        ranges = {
            "entry level": (0, 2),
            "fresher": (0, 1),
            "mid level": (2, 5),
            "senior level": (5, 100),
        }
        requested_range = ranges.get(experience_level)
        if requested_range:
            low, high = requested_range

            def experience_overlaps(job: Dict[str, Any]) -> bool:
                minimum = job.get("experience_min_years")
                maximum = job.get("experience_max_years")
                if minimum is None and maximum is None:
                    return False
                try:
                    job_min = float(minimum if minimum is not None else 0)
                    job_max = float(maximum if maximum is not None else 100)
                except (TypeError, ValueError):
                    return False
                return job_min <= high and job_max >= low

            before_direct = len(direct_jobs)
            before_related = len(related_jobs)
            unknown_count = sum(
                1 for job in direct_jobs + related_jobs
                if job.get("experience_min_years") is None
                and job.get("experience_max_years") is None
            )
            direct_jobs = [job for job in direct_jobs if experience_overlaps(job)]
            related_jobs = [job for job in related_jobs if experience_overlaps(job)]
            removed_count = (before_direct + before_related) - (len(direct_jobs) + len(related_jobs))
            if removed_count:
                coverage_notes.append(
                    f"Experience filter applied: {experience_level}. "
                    f"{removed_count} postings were excluded; "
                    f"{unknown_count} had no published experience range."
                )

    sources_ok = bool(sources)
    if direct_jobs:
        result_status = "matched"
    elif related_jobs:
        result_status = "related_only"
    elif sources_ok:
        result_status = "no_matches"
    else:
        result_status = "provider_error"

    return {
        # Only direct matches enter the role-specific market analysis.
        "jobs": direct_jobs,
        "related_jobs": related_jobs,
        "raw_jobs_count": raw_count,
        "unique_jobs_count": len(direct_jobs) + len(related_jobs),
        "direct_jobs_count": len(direct_jobs),
        "related_jobs_count": len(related_jobs),
        "enough_postings": len(direct_jobs) >= 5,
        "data_sources": sources,
        "provider_errors": provider_errors,
        "coverage_notes": coverage_notes,
        "result_status": result_status,
        "retry_count": state.get("retry_count", 0),
        "errors": provider_errors,
    }


# -----------------------------------------------------------------------------
# 5. Controlled retry and routing
# -----------------------------------------------------------------------------

def retry_search(state: ScoutState) -> Dict[str, Any]:
    retry_count = int(state.get("retry_count", 0) or 0) + 1
    plan = dict(state.get("search_plan", {}))
    plan["max_pages"] = MAX_SEARCH_PAGES
    warnings = list(state.get("warnings", []) or [])
    warnings.append(
        "No direct matches on the initial pass. Expanding provider pagination before finalizing the result."
    )
    return {
        "retry_count": retry_count,
        "search_plan": plan,
        "warnings": warnings,
    }


def route_after_search(state: ScoutState) -> str:
    if state.get("jobs"):
        return "analyze_jobs"

    plan = state.get("search_plan", {})
    can_expand = int(state.get("retry_count", 0) or 0) < int(
        state.get("max_retries", MAX_RETRIES) or MAX_RETRIES
    ) and int(plan.get("max_pages", INITIAL_SEARCH_PAGES)) < MAX_SEARCH_PAGES
    if can_expand:
        return "retry_search"

    # Produce an honest zero-direct-match report if providers responded.
    if state.get("result_status") in ("related_only", "no_matches"):
        return "analyze_jobs"
    return "finish_failed"


def route_after_retry(state: ScoutState) -> str:
    if int(state.get("retry_count", 0) or 0) <= int(
        state.get("max_retries", MAX_RETRIES) or MAX_RETRIES
    ):
        return "collect_jobs"
    return "finish_failed"


# -----------------------------------------------------------------------------
# 6. Market analysis
# -----------------------------------------------------------------------------

def analyze_jobs(state: ScoutState) -> Dict[str, Any]:
    jobs = state.get("jobs", []) or []
    request = state.get("request", {})
    role = request.get("target_role", "Not specified")
    location = request.get("target_location", "All locations")

    # analyze_market supports an empty list. This deliberately creates an
    # insufficient-data result instead of analyzing adjacent roles as if
    # they were exact matches for the requested role.
    result = analyze_market(jobs, role, location)
    limitations = list(result.get("limitations", []) or [])

    if not jobs:
        limitations.append(
            "No direct postings met the requested role/skill evidence criteria. Market demand and compensation for the exact role cannot be reliably estimated from this run."
        )
    if state.get("related_jobs"):
        limitations.append(
            f"{len(state.get('related_jobs', []))} related-role postings were found. They are kept separate and excluded from exact-role demand and compensation calculations."
        )

    result["limitations"] = list(dict.fromkeys(limitations))
    result["data_sources"] = state.get("data_sources", [])
    result["related_jobs_count"] = len(state.get("related_jobs", []) or [])

    return {
        "analysis_batches": [result],
        "demand_analysis": result.get("demand", {}),
        "compensation_analysis": result.get("compensation", {}),
        "skills_analysis": result.get("skills", {}),
        "employer_analysis": result.get("employers", {}),
        "run_status": "analyzed" if jobs else "analyzed_with_limited_data",
    }


# -----------------------------------------------------------------------------
# 7. Structured report generation
# -----------------------------------------------------------------------------

def generate_report(state: ScoutState) -> Dict[str, Any]:
    batches = state.get("analysis_batches", []) or []
    if not batches:
        return {
            "errors": ["Market analysis is missing."],
            "run_status": "failed",
        }

    analysis = batches[-1]
    request = state.get("request", {})
    direct_count = len(state.get("jobs", []) or [])
    related_count = len(state.get("related_jobs", []) or [])
    role = request.get("target_role", "Not specified")
    location = request.get("target_location", "All locations")

    market_summary = (
        f"Analysis of {direct_count} direct-match job postings for {role}."
        if direct_count
        else (
            f"No direct-match postings were verified for {role} in {location}. "
            f"{related_count} related-role postings were found, but they were "
            "excluded from exact-role market calculations."
        )
    )

    recommendations = [
        "Validate findings against additional job-market sources.",
        "Review frequently requested skills when planning recruitment.",
        "Treat compensation conclusions cautiously when salary data is limited.",
    ]
    if not direct_count:
        recommendations.insert(
            0,
            "Broaden the search across additional providers or adjust the role/location criteria before drawing conclusions about this exact role.",
        )

    demand = analysis.get("demand", {})
    overall_confidence = demand.get("confidence", "Low")
    brief_data: Dict[str, Any] = {
        "report_title": "Talent Market Intelligence Brief",
        "target_role": analysis.get("target_role", role),
        "target_location": analysis.get("target_location", location),
        "total_jobs_analyzed": analysis.get("total_jobs_analyzed", direct_count),
        "data_sources": analysis.get("data_sources", state.get("data_sources", [])),
        "data_collection_date": date.today().isoformat(),
        "demand": analysis["demand"],
        "compensation": analysis["compensation"],
        "skills": analysis["skills"],
        "employers": analysis["employers"],
        "market_summary": market_summary,
        "recommendations": recommendations,
        "limitations": analysis.get("limitations", []),
        "overall_confidence": overall_confidence,
    }
    if request.get("experience_level"):
        brief_data["experience_level"] = request["experience_level"]

    brief = MarketBrief.model_validate(brief_data)
    json_report = brief.model_dump()

    markdown = f"""# {brief.report_title}

**Target role:** {brief.target_role}

**Target location:** {brief.target_location}

**Collection date:** {brief.data_collection_date}

**Direct-match postings analyzed:** {direct_count}

**Related-role postings (excluded from exact-role analysis):** {related_count}

## Market summary

{brief.market_summary}

## Job demand

- Demand level: {brief.demand.demand_level}
- Postings analyzed: {brief.demand.total_postings}
- Confidence: {brief.demand.confidence}

### Findings

{chr(10).join('- ' + item for item in brief.demand.key_findings)}

## Compensation

- Currency: {brief.compensation.currency or 'Not reported'}
- Postings with salary: {brief.compensation.postings_with_salary}
- Minimum: {brief.compensation.minimum_salary}
- Median: {brief.compensation.median_salary}
- Maximum: {brief.compensation.maximum_salary}

## Top skills

{chr(10).join('- ' + item.skill + ': ' + str(item.posting_count) + ' postings (' + str(item.percentage) + '%)' for item in brief.skills.top_skills)}

## Employers

{chr(10).join('- ' + item.company + ': ' + str(item.posting_count) + ' postings' for item in brief.employers.employers)}

## Recommendations

{chr(10).join('- ' + item for item in brief.recommendations)}

## Limitations

{chr(10).join('- ' + item for item in brief.limitations)}
"""

    final_status = "completed" if direct_count else "completed_with_limited_data"
    return {
        "market_brief": json_report,
        "json_report": json_report,
        "markdown_report": markdown,
        "run_status": final_status,
    }


# -----------------------------------------------------------------------------
# 8. Failure handling and conditional routing
# -----------------------------------------------------------------------------

def finish_failed(state: ScoutState) -> Dict[str, Any]:
    errors = list(state.get("errors", []) or [])
    if not errors:
        errors = ["The workflow could not complete because no provider returned usable data."]
    return {
        "run_status": "failed",
        "errors": errors,
    }


def route_after_validation(state: ScoutState) -> str:
    if state.get("is_request_clear"):
        return "create_search_plan"
    if state.get("clarification_questions") and not state.get("clarification_completed"):
        return "clarify_request"
    return "finish_failed"


def route_after_approval(state: ScoutState) -> str:
    return "collect_jobs" if state.get("search_plan_approved") else "finish_failed"


def route_after_analysis(state: ScoutState) -> str:
    return "generate_report" if state.get("analysis_batches") else "finish_failed"


# -----------------------------------------------------------------------------
# 9. Build and compile graph
# -----------------------------------------------------------------------------

def build_graph():
    workflow = StateGraph(ScoutState)
    workflow.add_node("validate_request", validate_request)
    workflow.add_node("clarify_request", clarify_request)
    workflow.add_node("create_search_plan", create_search_plan)
    workflow.add_node("approve_search_plan", approve_search_plan)
    workflow.add_node("collect_jobs", collect_jobs)
    workflow.add_node("retry_search", retry_search)
    workflow.add_node("analyze_jobs", analyze_jobs)
    workflow.add_node("generate_report", generate_report)
    workflow.add_node("finish_failed", finish_failed)

    workflow.add_edge(START, "validate_request")
    workflow.add_conditional_edges(
        "validate_request",
        route_after_validation,
        {
            "create_search_plan": "create_search_plan",
            "clarify_request": "clarify_request",
            "finish_failed": "finish_failed",
        },
    )
    workflow.add_edge("clarify_request", "validate_request")
    workflow.add_edge("create_search_plan", "approve_search_plan")
    workflow.add_conditional_edges(
        "approve_search_plan",
        route_after_approval,
        {"collect_jobs": "collect_jobs", "finish_failed": "finish_failed"},
    )
    workflow.add_conditional_edges(
        "collect_jobs",
        route_after_search,
        {
            "analyze_jobs": "analyze_jobs",
            "retry_search": "retry_search",
            "finish_failed": "finish_failed",
        },
    )
    workflow.add_conditional_edges(
        "retry_search",
        route_after_retry,
        {"collect_jobs": "collect_jobs", "finish_failed": "finish_failed"},
    )
    workflow.add_conditional_edges(
        "analyze_jobs",
        route_after_analysis,
        {"generate_report": "generate_report", "finish_failed": "finish_failed"},
    )
    workflow.add_edge("generate_report", END)
    workflow.add_edge("finish_failed", END)

    return workflow.compile(checkpointer=MemorySaver())


# Import this in app.py.
scout_graph = build_graph()
