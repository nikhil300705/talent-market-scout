
import json
import uuid
from datetime import datetime
from pathlib import Path

import streamlit as st
from langgraph.types import Command

from agent.graph import scout_graph
from reports.generator import save_reports


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="Talent Market Scout",
    page_icon="📊",
    layout="wide",
)

st.title("Talent Market Scout")
st.caption(
    "AI-powered talent market intelligence and workforce analysis"
)
st.markdown("---")


# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------

if "report" not in st.session_state:
    st.session_state.report = None

if "error" not in st.session_state:
    st.session_state.error = None

if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())


def get_graph_config():
    return {
        "configurable": {
            "thread_id": st.session_state.thread_id,
        }
    }


def safe_count(value, fallback=0):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return fallback



def display_value(value, default="Not provided"):
    """Convert nested API values into readable dashboard text."""
    if value is None or value == "":
        return default

    if isinstance(value, dict):
        for key in ("display", "name", "label", "value", "employer"):
            candidate = value.get(key)
            if candidate not in (None, ""):
                return str(candidate)

        return ", ".join(
            f"{key}: {item}"
            for key, item in value.items()
            if item not in (None, "")
        ) or default

    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or default

    return str(value)


def format_location(value):
    if isinstance(value, dict):
        parts = [
            value.get("city"),
            value.get("state"),
            value.get("country"),
        ]
        location_text = ", ".join(
            str(part) for part in parts if part
        )
        if value.get("remote"):
            location_text = f"{location_text} (Remote)".strip()
        return location_text or display_value(value)

    return display_value(value)


def format_salary(value):
    if isinstance(value, dict):
        label = value.get("label")
        if label:
            return str(label)

        minimum = value.get("min")
        maximum = value.get("max")
        currency = value.get("currency", "")
        period = value.get("period", "")

        if minimum is not None and maximum is not None:
            return f"{currency} {minimum:,}–{maximum:,} / {period}".strip()
        if minimum is not None:
            return f"{currency} {minimum:,}+ / {period}".strip()

    return display_value(value)


def format_job_salary(job):
    """Display normalized salary fields or the provider's nested salary object."""
    nested = job.get("salary") or job.get("salary_range")
    if nested not in (None, ""):
        return format_salary(nested)

    minimum = job.get("salary_min")
    maximum = job.get("salary_max")
    if minimum is None and maximum is None:
        return "Not disclosed"

    currency = job.get("salary_currency") or "INR"
    period = job.get("salary_period") or "period not specified"

    def amount(value):
        try:
            return f"{float(value):,.0f}"
        except (TypeError, ValueError):
            return str(value)

    if minimum is not None and maximum is not None:
        return f"{currency} {amount(minimum)}–{amount(maximum)} / {period}"
    if minimum is not None:
        return f"{currency} {amount(minimum)}+ / {period}"
    return f"Up to {currency} {amount(maximum)} / {period}"


def format_experience(value):
    if isinstance(value, dict):
        label = value.get("label")
        if label:
            return str(label)
        minimum = value.get("min_years")
        maximum = value.get("max_years")
        if minimum is not None and maximum is not None:
            return f"{minimum}–{maximum} years"
        if minimum is not None:
            return f"{minimum}+ years"
    return display_value(value)


def format_job_experience(job):
    """Display provider text first, then normalized numeric experience."""
    value = job.get("experience") or job.get("experience_level")
    if value not in (None, ""):
        return format_experience(value)

    minimum = job.get("experience_min_years")
    maximum = job.get("experience_max_years")
    if minimum is not None and maximum is not None:
        return f"{minimum:g}–{maximum:g} years"
    if minimum is not None:
        return f"{minimum:g}+ years"
    if maximum is not None:
        return f"Up to {maximum:g} years"
    return "Not disclosed"


def prepare_job_table(records):
    """Build a clean, consistent table from normalized or raw job records."""
    rows = []

    for job in records:
        if not isinstance(job, dict):
            continue

        company = job.get("company") or job.get("employer")
        if isinstance(company, dict):
            company_name = (
                company.get("display")
                or company.get("name")
                or company.get("employer")
                or "Not disclosed"
            )
        else:
            company_name = display_value(company, "Not disclosed")

        apply_url = (
            job.get("apply_url")
            or job.get("url")
            or job.get("job_url")
            or job.get("source_url")
            or ""
        )

        rows.append(
            {
                "Job Title": display_value(job.get("title")),
                "Company": company_name,
                "Location": format_location(job.get("location")),
                "Salary": format_job_salary(job),
                "Experience": format_job_experience(job),
                "Work Mode": display_value(
                    job.get("work_mode")
                    or ("Remote" if job.get("remote") else None)
                ),
                "Job Type": display_value(
                    job.get("job_type") or job.get("employment_type")
                ),
                "Source": display_value(job.get("source")),
                "Apply Link": apply_url,
            }
        )

    return rows


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------

with st.sidebar:
    st.header("Market Research Settings")

    role = st.text_input(
        "Target job role",
        placeholder="e.g. Python Developer",
    )

    location = st.text_input(
        "Target location",
        placeholder="e.g. India",
    )

    experience = st.selectbox(
        "Experience level",
        ["Any", "Entry Level", "Mid Level", "Senior Level"],
    )

    target_count = st.slider(
        "Target number of job postings",
        min_value=10,
        max_value=100,
        value=20,
        step=10,
    )

    run_button = st.button(
        "Run Market Analysis",
        type="primary",
        width="stretch",
    )


# --------------------------------------------------
# START WORKFLOW
# --------------------------------------------------

st.subheader("Market Intelligence Dashboard")

if run_button:
    # A blank or broad request is allowed to reach LangGraph so the agent can
    # ask for clarification instead of blocking the user in the sidebar.
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.report = None
    st.session_state.error = None

    initial_state = {
        "request": {
            "target_role": role.strip(),
            "target_location": location.strip(),
            "experience_level": experience,
            "target_job_count": target_count,
        },
        "errors": [],
        "warnings": [],
        "assumptions": [],
        "retry_count": 0,
        "max_retries": 2,
        "jobs": [],
        "related_jobs": [],
        "search_queries": [],
        "clarification_answers": {},
        "questions_asked": [],
        "clarification_completed": False,
    }

    try:
        with st.spinner("Preparing your talent market research..."):
            result = scout_graph.invoke(
                initial_state,
                config=get_graph_config(),
            )

        st.session_state.report = result
        st.session_state.error = None
        st.rerun()

    except Exception as exc:
        st.session_state.error = str(exc)


# --------------------------------------------------
# DISPLAY ERRORS
# --------------------------------------------------

if st.session_state.error:
    st.error(f"Analysis failed: {st.session_state.error}")


# --------------------------------------------------
# DISPLAY RESULTS
# --------------------------------------------------

report = st.session_state.report

if report:

    interruptions = report.get("__interrupt__", [])

    # --------------------------------------------------
    # HUMAN-IN-THE-LOOP: CLARIFICATION OR SEARCH APPROVAL
    # --------------------------------------------------

    if interruptions:
        for index, interruption in enumerate(interruptions):
            interrupt_data = getattr(interruption, "value", {})
            if not isinstance(interrupt_data, dict):
                interrupt_data = {"message": str(interrupt_data)}

            interrupt_type = interrupt_data.get("type")

            # First pause: ask for missing or ambiguous hiring details.
            if interrupt_type == "request_clarification":
                st.info(interrupt_data.get(
                    "message",
                    "I need a little more detail before searching for jobs.",
                ))
                st.subheader("Clarify Your Hiring Request")

                questions = interrupt_data.get("questions", []) or []
                with st.form("request_clarification_form"):
                    clarification_answers = {}
                    for question in questions:
                        field = question.get("field", "")
                        if not field:
                            continue
                        clarification_answers[field] = st.text_input(
                            question.get("question", field.replace("_", " ").title()),
                            placeholder=question.get("placeholder", ""),
                            key=f"clarification_{field}",
                        )

                    clarification_submitted = st.form_submit_button(
                        "Submit Clarification",
                        type="primary",
                        width="stretch",
                    )

                if clarification_submitted:
                    clarification_answers = {
                        key: str(value or "").strip()
                        for key, value in clarification_answers.items()
                    }
                    if not clarification_answers.get("target_role", "").strip() and any(
                        q.get("field") == "target_role" for q in questions
                    ):
                        st.error("Please provide the target job role before continuing.")
                    else:
                        try:
                            with st.spinner("Updating your request and preparing the search plan..."):
                                result = scout_graph.invoke(
                                    Command(resume=clarification_answers),
                                    config=get_graph_config(),
                                )
                            st.session_state.report = result
                            st.session_state.error = None
                            st.rerun()
                        except Exception as exc:
                            st.session_state.error = str(exc)
                            st.error(f"Could not resume after clarification: {exc}")

            # Second pause: ask the user to approve the generated search plan.
            else:
                st.warning(
                    "Your request is ready. Review the search plan before the agent collects job postings."
                )
                st.subheader("Review Job Search Plan")
                st.write(interrupt_data.get(
                    "message",
                    "Please review the proposed search plan.",
                ))

                search_plan = interrupt_data.get("search_plan", {})
                if search_plan:
                    st.json(search_plan)

                st.markdown("**Do you approve this search plan?**")
                approve_col, reject_col = st.columns(2)

                with approve_col:
                    approve_button = st.button(
                        "Approve Search Plan",
                        type="primary",
                        width="stretch",
                        key=f"approve_{index}",
                    )

                with reject_col:
                    reject_button = st.button(
                        "Reject Search Plan",
                        width="stretch",
                        key=f"reject_{index}",
                    )

                if approve_button:
                    try:
                        with st.spinner("Approval received. Continuing research..."):
                            result = scout_graph.invoke(
                                Command(resume="approve"),
                                config=get_graph_config(),
                            )
                        st.session_state.report = result
                        st.session_state.error = None
                        st.rerun()
                    except Exception as exc:
                        st.session_state.error = str(exc)
                        st.error(f"Could not resume workflow: {exc}")

                if reject_button:
                    try:
                        result = scout_graph.invoke(
                            Command(resume="reject"),
                            config=get_graph_config(),
                        )
                        st.session_state.report = result
                        st.session_state.error = None
                        st.rerun()
                    except Exception as exc:
                        st.session_state.error = str(exc)
                        st.error(f"Could not reject search plan: {exc}")

    # --------------------------------------------------
    # WORKFLOW RESULTS
    # --------------------------------------------------

    else:

        run_status = report.get("run_status", "unknown")

        if run_status == "completed":
            st.success("Workflow execution completed.")
        elif run_status == "cancelled":
            st.warning("The search plan was rejected.")
        elif run_status == "failed":
            st.error("The workflow could not complete.")
        else:
            st.info(f"Workflow status: {run_status}")

        jobs = report.get("jobs", []) or []
        related_jobs = report.get("related_jobs", []) or []
        market = report.get("market_brief") or {}

        # --------------------------------------------------
        # JOB COUNTS
        # --------------------------------------------------

        direct_count = len(jobs)
        related_count = len(related_jobs)

        total_unique = safe_count(
            report.get("unique_jobs_count"),
            direct_count + related_count,
        )

        if total_unique < direct_count + related_count:
            total_unique = direct_count + related_count

        st.subheader("Job Collection Overview")

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Direct Matches",
            direct_count,
            help="Postings verified against the requested role.",
        )

        col2.metric(
            "Related Jobs",
            related_count,
            help="Related postings that were not verified as exact matches.",
        )

        col3.metric(
            "Total Unique Postings",
            total_unique,
        )

        col4.metric(
            "Confidence",
            market.get("overall_confidence", "Low"),
        )

        st.caption(
            f"Target role: {market.get('target_role', role or 'N/A')} "
            f"| Location: {market.get('target_location', location or 'N/A')}"
        )

        st.markdown("---")

        # --------------------------------------------------
        # MARKET SUMMARY
        # --------------------------------------------------

        if market:

            st.subheader("Market Summary")

            st.write(
                market.get(
                    "market_summary",
                    "No market summary available.",
                )
            )

            demand = market.get("demand", {})
            compensation = market.get("compensation", {})

            left, right = st.columns(2)

            with left:
                st.subheader("Hiring Demand")
                st.json(demand)

            with right:
                st.subheader("Compensation Insights")
                st.json(compensation)

            # --------------------------------------------------
            # SKILLS
            # --------------------------------------------------

            st.subheader("Skills Analysis")
            st.json(market.get("skills", {}))

            # --------------------------------------------------
            # EMPLOYERS
            # --------------------------------------------------

            st.subheader("Employer Landscape")
            st.json(market.get("employers", {}))

            # --------------------------------------------------
            # RECOMMENDATIONS
            # --------------------------------------------------

            st.subheader("Recommendations")

            recommendations = market.get("recommendations", [])

            if recommendations:
                for item in recommendations:
                    st.write(f"• {item}")
            else:
                st.info("No recommendations available.")

            # --------------------------------------------------
            # LIMITATIONS
            # --------------------------------------------------

            st.subheader("Research Limitations")

            limitations = market.get("limitations", [])

            if limitations:
                for item in limitations:
                    st.write(f"• {item}")
            else:
                st.info("No limitations were reported.")

        else:
            st.warning(
                "The workflow completed, but no market brief "
                "was returned."
            )

        # --------------------------------------------------
        # DIRECT JOB POSTINGS
        # --------------------------------------------------

        if jobs:
            st.markdown("---")
            st.subheader("Verified Direct-Match Postings")

            direct_table = prepare_job_table(jobs)
            if direct_table:
                st.dataframe(
                    direct_table,
                    column_config={
                        "Apply Link": st.column_config.LinkColumn(
                            "Apply Link",
                            display_text="Open job",
                        )
                    },
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.info("No displayable direct-match job records were returned.")

        else:
            st.info(
                "No direct-match postings were verified. "
                "Exact-role demand and compensation cannot "
                "be calculated from related jobs."
            )

        # --------------------------------------------------
        # RELATED JOB POSTINGS
        # --------------------------------------------------

        if related_jobs:
            st.markdown("---")
            st.subheader("Related Job Postings")

            st.caption(
                "These postings are displayed for additional context. "
                "They are excluded from exact-role market calculations."
            )

            related_table = prepare_job_table(related_jobs)
            if related_table:
                st.dataframe(
                    related_table,
                    column_config={
                        "Apply Link": st.column_config.LinkColumn(
                            "Apply Link",
                            display_text="Open job",
                        )
                    },
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.info("No displayable related-job records were returned.")

        # --------------------------------------------------
        # REPORT DOWNLOADS
        # --------------------------------------------------

        st.markdown("---")
        st.subheader("Download Market Report")

        if market:

            try:
                report_files = save_reports(market)

                markdown_path = Path(
                    report_files["markdown_path"]
                )

                json_path = Path(
                    report_files["json_path"]
                )

                download_col1, download_col2 = st.columns(2)

                with download_col1:
                    if markdown_path.exists():
                        st.download_button(
                            label="Download Markdown Report",
                            data=markdown_path.read_bytes(),
                            file_name="talent_market_report.md",
                            mime="text/markdown",
                            width="stretch",
                        )
                    else:
                        st.warning("Markdown report was not generated.")

                with download_col2:
                    if json_path.exists():
                        st.download_button(
                            label="Download JSON Report",
                            data=json_path.read_bytes(),
                            file_name="talent_market_report.json",
                            mime="application/json",
                            width="stretch",
                        )
                    else:
                        st.warning("JSON report was not generated.")

            except Exception as exc:
                st.warning(f"Report export issue: {exc}")

        else:
            st.info("Report downloads are unavailable because no market brief was generated.")

        # --------------------------------------------------
        # EXECUTION DETAILS
        # --------------------------------------------------

        with st.expander("Execution Details"):

            st.write("Run status:", run_status)
            st.write(
                "Search queries:",
                report.get("search_queries", []),
            )
            st.write(
                "Data sources:",
                report.get("data_sources", []),
            )
            st.write(
                "Raw jobs:",
                report.get("raw_jobs_count", 0),
            )
            st.write(
                "Unique jobs:",
                total_unique,
            )
            st.write(
                "Warnings:",
                report.get("warnings", []),
            )
            st.write(
                "Experience / coverage notes:",
                report.get("coverage_notes", []),
            )
            st.write(
                "Errors:",
                report.get("errors", []),
            )


# --------------------------------------------------
# EMPTY STATE
# --------------------------------------------------

else:
    if not st.session_state.error:
        st.info(
            "Enter a job role and location in the sidebar, "
            "then run your first market analysis."
        )


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.markdown("---")

st.caption(
    f"Talent Market Scout | Version 1.0 | "
    f"{datetime.now().strftime('%d %b %Y')}"
)
