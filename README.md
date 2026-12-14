# 🚀 Talent Market Scout

An evidence-based talent market intelligence application built using **Python, Streamlit, LangGraph, Pydantic, and public job-board APIs**.

Talent Market Scout transforms a hiring request into a structured market intelligence brief covering job demand, compensation, required skills, employers, and market limitations.

**Repository:** https://github.com/nikhil300705/talent-market-scout

---

## 📌 Features

- **Smart Request Intake:** Accepts target job role, location, experience level, and desired number of job postings.
- **Request Clarification:** Detects broad or incomplete hiring requests and asks clarifying questions.
- **Human-in-the-Loop:** Pauses for user approval before collecting job postings.
- **Multi-Source Job Search:** Collects job postings from public job-board sources.
- **Role Matching:** Separates direct job matches from related-role postings.
- **Experience Filtering:** Filters postings according to the requested experience level.
- **Job Deduplication:** Removes duplicate job postings.
- **Market Analysis:** Analyzes hiring demand, compensation, technical skills, and employers.
- **Structured Reports:** Generates JSON and Markdown market intelligence reports.
- **Interactive Dashboard:** Presents market insights through a Streamlit interface.

---

## 🏗️ System Architecture

The application uses LangGraph to coordinate the hiring request, clarification, approval, job collection, analysis, and report-generation stages.

### Workflow

```text
          Hiring Request
                 |
                 v
          Validate Request
                 |
          Is request clear?
             /       \
           No         Yes
           |           |
           v           |
    Ask Clarification  |
           |           |
           v           |
    Resume with Answer |
           |           |
           +-----+-----+
                 |
                 v
          Create Search Plan
                 |
                 v
          Human Approval
                 |
           Approved?
            /     \
          No       Yes
          |         |
          v         v
       Stop     Collect Jobs
                     |
                     v
              Normalize Jobs
                     |
                     v
               Match Roles
                     |
                     v
              Apply Filters
                     |
                     v
               Deduplicate
                     |
                     v
           Enough Direct Matches?
                /       \
              No         Yes
              |           |
              v           |
        Broaden Search    |
              |           |
              +-----+-----+
                    |
                    v
             Analyze Market
                    |
                    v
          Generate Structured
              Market Brief
                    |
                    v
              JSON + Markdown
```

### Human-in-the-Loop Design

The application uses LangGraph's `interrupt()` and resume functionality with a checkpointed `MemorySaver`.

There are two important human interaction points:

1. **Request clarification:** When a hiring request is broad or incomplete, the agent pauses and asks the user for additional information.
2. **Search-plan approval:** Before collecting job postings, the agent presents its search plan and waits for approval.

This ensures that job collection begins only after the user's requirements are understood and the search plan is approved.

---

## 🔎 Data Sources

The application uses geography-aware job-source selection.

| Search Geography | Job Sources |
|---|---|
| India | Youth4work, JobsForce India |
| Other locations | Arbeitnow |

Provider responses are normalized into a common job structure.

The search layer applies role matching, location filtering, experience filtering, and deduplication.

Direct matches and related-role postings are maintained separately. Market calculations use verified direct matches only.

---

## 📊 Market Intelligence Analysis

The application produces four main categories of market insights.

### 1. Hiring Demand
Analyzes the number of collected job postings and classifies observed demand.

### 2. Compensation Insights
Calculates available salary statistics, including minimum, median, and maximum compensation.

### 3. Skills Analysis
Identifies frequently requested technical skills and their occurrence across collected job postings.

### 4. Employer Landscape
Identifies employers, posting counts, job titles, and locations represented in the collected dataset.

Each analysis includes confidence information and limitations based on the available data.

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application logic |
| Streamlit | Interactive dashboard |
| LangGraph | Agent workflow orchestration |
| LangChain | Supporting agent framework |
| Pydantic | Structured data validation |
| Requests | Job-source API communication |
| Pytest | Automated testing |
| JSON | Structured report output |
| Markdown | Human-readable reports |

---

## 📁 Project Structure

```text
talent-market-scout/
│
├── agent/
│   ├── __init__.py
│   ├── graph.py
│   └── state.py
│
├── analysis/
│   ├── __init__.py
│   └── scorer.py
│
├── config/
│   ├── __init__.py
│   └── settings.py
│
├── reports/
│   ├── __init__.py
│   └── generator.py
│
├── schemas/
│   ├── __init__.py
│   └── talent.py
│
├── tools/
│   ├── __init__.py
│   ├── job_search.py
│   └── test_scorer.py
│
├── tests/
│   ├── __init__.py
│   ├── test_clarification.py
│   ├── test_job_search.py
│   ├── test_job_search_experience.py
│   ├── test_role_quality.py
│   ├── test_scorer.py
│   └── test_search_plan.py
│
├── samples/
│
├── docs/
│   └── TECHNICAL_WRITEUP.md
│
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## ⚙️ Installation and Setup

### Prerequisites

- Python 3.10 or newer
- pip
- Git
- Internet connection

### 1. Clone the repository

```bash
git clone https://github.com/nikhil300705/talent-market-scout.git

cd talent-market-scout
```

### 2. Create a virtual environment

**macOS / Linux**

```bash
python3 -m venv .venv

source .venv/bin/activate
```

**Windows**

```bash
python -m venv .venv

.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create your local `.env` file from the example:

```bash
cp .env.example .env
```

Open `.env` and configure your own credentials.

Example configuration:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

**Important:** Never commit your actual `.env` file or API credentials to GitHub.

### 5. Run the application

```bash
streamlit run app.py
```

Open the local URL provided by Streamlit:

```text
http://localhost:8501
```

---

## 🧪 Running Tests

The project includes automated tests for request clarification, search planning, job matching, experience filtering, and market analysis.

Run the complete test suite:

```bash
pytest -q
```

**Development test result:** 34 tests passed.

---

## 📄 Reports

After a successful workflow execution, the application generates:

- **JSON Report:** Structured market intelligence data.
- **Markdown Report:** Readable market intelligence brief.

Reports include hiring demand, compensation, skills, employer insights, confidence, and research limitations.

The two required example runs are maintained separately under the `samples/` directory.

---

## ⚠️ Limitations

- Job-board APIs may experience connection failures, timeouts, or incomplete responses.
- Collected postings represent a sample and not the complete job market.
- Compensation analysis depends on salary information published by employers.
- Small datasets produce lower-confidence market conclusions.
- Experience and role classification depend on the information available in job postings.
- Historical data is not currently available for long-term market trend comparisons.

---

## 🚀 Future Improvements

- Integrate additional job-board providers.
- Improve role and skill extraction accuracy.
- Introduce historical market-data tracking.
- Expand salary benchmarking and market comparisons.
- Add an LLM-driven search-planning and tool-selection layer.
- Deploy the application for public access.

---

## 📑 Technical Documentation

The one-page technical write-up covers:

- System architecture
- Human-in-the-loop design
- Failure modes
- Future improvements

See [`docs/TECHNICAL_WRITEUP.md`](docs/TECHNICAL_WRITEUP.md).

---

## 👨‍💻 Author

**Appari Nikhileswar**

GitHub: https://github.com/nikhil300705

---

⭐ If you find this project useful, consider giving the repository a star.
