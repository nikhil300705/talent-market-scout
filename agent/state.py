from typing import Any, Dict, List, Optional, TypedDict


class ScoutState(TypedDict, total=False):
    """Shared state for the Talent Market Scout LangGraph workflow."""

    # Original hiring request
    request: Dict[str, Any]

    # Clarification and human-in-the-loop
    is_request_clear: bool
    clarification_questions: List[Dict[str, Any]]
    clarification_answers: Dict[str, Any]
    questions_asked: List[Dict[str, Any]]
    clarification_completed: bool

    # Search planning and approval
    search_plan: Dict[str, Any]
    search_queries: List[str]
    search_plan_approved: bool

    # Job collection: exact matches and adjacent roles are separate
    jobs: List[Dict[str, Any]]
    related_jobs: List[Dict[str, Any]]
    raw_jobs_count: int
    unique_jobs_count: int
    direct_jobs_count: int
    related_jobs_count: int
    target_job_count: int
    retry_count: int
    max_retries: int
    enough_postings: bool
    data_sources: List[str]
    provider_errors: List[str]
    coverage_notes: List[str]
    result_status: str

    # Market analysis (computed from direct matches only)
    analysis_batches: List[Dict[str, Any]]
    demand_analysis: Dict[str, Any]
    compensation_analysis: Dict[str, Any]
    skills_analysis: Dict[str, Any]
    employer_analysis: Dict[str, Any]

    # Final structured report
    market_brief: Optional[Dict[str, Any]]
    markdown_report: Optional[str]
    json_report: Optional[Dict[str, Any]]

    # Execution tracking and error handling
    errors: List[str]
    warnings: List[str]
    assumptions: List[str]
    run_status: str
    run_id: str
