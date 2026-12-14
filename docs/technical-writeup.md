# Talent Market Scout
### Technical Architecture and Design Decisions

## 1. Architecture

Talent Market Scout is an evidence-based talent market research application built with Python, Streamlit, LangGraph, and Pydantic. It transforms hiring requirements into structured market intelligence using public job-board data.

The application follows a modular, agent-driven architecture:

- **Streamlit – User Interface:** Collects the target role, location, experience level, and desired number of job postings. Displays market insights and provides JSON and Markdown report downloads.
- **LangGraph – Workflow Orchestration:** Coordinates request validation, clarification, search-plan creation, human approval, job collection, retry handling, analysis, and report generation.
- **Job Search Layer:** Uses geography-aware job sources, including Youth4work and JobsForce India for India, and Arbeitnow for other locations. Normalizes provider responses into a common structure.
- **Matching and Analysis Layer:** Applies role, location, and experience filters; deduplicates postings; separates direct matches from related roles; and analyzes job demand, compensation, skills, and employers.
- **Pydantic – Structured Data:** Defines validated models for talent profiles, job profiles, evidence, and market analysis.
- **Report Generator:** Produces structured JSON and readable Markdown market briefs.

The workflow is organized as a LangGraph state machine:

`Validate Request → Clarify if Needed → Create Search Plan → Human Approval → Collect Jobs → Retry if Needed → Analyze Jobs → Generate Reports`

A checkpointed workflow allows execution to pause and resume at human-review stages.

## 2. Human-in-the-Loop

Human oversight is a core design decision rather than an optional feature.

**Request clarification:** When a request is too broad or lacks essential role information, the workflow pauses and asks a clarifying question. For example, a request for a general "Developer" role can trigger a question asking whether the user means Backend, Frontend, or Full Stack development. The user's answer is incorporated before search planning continues.

**Search-plan approval:** Once the request is sufficiently clear, the agent creates a search plan containing relevant job-search queries. The workflow pauses again so the user can review and approve or reject the plan before job collection begins.

LangGraph's interrupt/resume mechanism and checkpointing support these interactions while preserving workflow state. This approach improves transparency, reduces unnecessary searches, and keeps important decisions under human control.

## 3. Failure Modes and Handling

The application is designed to handle incomplete data and unreliable external job sources:

| Failure scenario | Handling strategy |
|---|---|
| Ambiguous hiring request | Pause for clarification before planning the search. |
| Job-source/API failure | Capture provider errors and expose them in execution details. |
| No exact-role matches | Expand search coverage and show related roles separately. |
| Duplicate job postings | Normalize records and deduplicate before analysis. |
| Missing salary information | Preserve unavailable values instead of inventing compensation figures. |
| Missing experience information | Apply experience filtering carefully and report relevant limitations. |
| Insufficient search results | Use bounded retries and pagination expansion. |

Market calculations prioritize direct-role matches. Related roles are presented separately for additional context, preventing broader results from being mistaken for exact-role market evidence.

The application also communicates data limitations so users can interpret results without treating incomplete job-board information as definitive market statistics.

## 4. What's Next

The next development priorities are:

1. **Data coverage:** Integrate additional reliable job sources and improve geographic coverage.
2. **Data quality:** Improve job freshness detection, duplicate identification, and experience-level extraction.
3. **Market intelligence:** Expand salary coverage and improve role-specific skill and compensation analysis.
4. **Reliability:** Add broader integration tests, end-to-end workflow tests, and stronger provider-failure testing.
5. **Deployment:** Deploy the Streamlit application with secure environment-variable management.
6. **Explainability:** Improve evidence traceability so users can understand which job postings support each market insight.

The long-term objective is to build a transparent and extensible talent-market research agent that supports hiring decisions with structured, traceable job-market evidence.