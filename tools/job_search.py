
"""
Talent Market Scout - Job Search Tool

Providers:
- JobsForce India: Indian job listings.
- Arbeitnow: International listings, primarily Europe and remote.

Features:
- Provider-specific normalization.
- Strict role and location matching.
- Separate direct and related job results.
- Duplicate removal.
- Retry handling.
- Backward-compatible job_matches() function.
"""

import html
import logging
import re
import time
from typing import Any, Dict, List, Optional

import requests
from langchain_core.tools import tool


logger = logging.getLogger(__name__)

JOBSFORCE_API_URL = "https://jobsforceindia.com/api/public/v1/jobs"
YOUTH4WORK_API_URL = "https://mcp.youth4work.com/api/v1/public/tools/search_jobs"
ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"

REQUEST_TIMEOUT = 20
MAX_PAGES = 3
MAX_RETRIES = 3
JOBSFORCE_PER_PAGE = 20

COUNTRY_ALIASES = {
    "india": ["india", "indian"],
    "united states": ["united states", "usa", "u.s.", "us"],
    "united kingdom": ["united kingdom", "uk", "u.k.", "britain"],
    "germany": ["germany", "deutschland"],
    "canada": ["canada"],
    "australia": ["australia"],
}

# Generic title words identify a role family. They must not replace a
# requested specialization such as backend, frontend, Python, or Java.
ROLE_TERMS = {
    "developer",
    "engineer",
    "programmer",
    "software",
    "application",
    "backend",
    "frontend",
    "fullstack",
    "full-stack",
}

ROLE_ANCHORS = {"developer", "engineer", "programmer"}
GENERIC_ROLE_WORDS = ROLE_ANCHORS | {"software", "application"}
ROLE_LABEL_ENDINGS = {
    "developer", "engineer", "programmer", "analyst", "scientist",
    "architect", "administrator", "manager", "consultant", "designer",
    "specialist", "technician", "tester", "intern", "recruiter",
    "executive", "officer", "coordinator",
}


def _role_match_tokens(value: Any) -> List[str]:
    """Tokenize role text consistently, including hyphenated role names."""
    return normalize_text(value).replace("-", " ").split()


def _is_role_label(value: Any) -> bool:
    """Return True when a provider tag is a job title rather than a skill."""
    tokens = _role_match_tokens(value)
    return bool(tokens) and tokens[-1] in ROLE_LABEL_ENDINGS


# ---------------------------------------------------------
# Text normalization
# ---------------------------------------------------------

def clean_html(value: Optional[str]) -> str:
    """Convert HTML descriptions into readable plain text."""

    if not value:
        return ""

    value = re.sub(
        r"<script.*?</script>",
        " ",
        str(value),
        flags=re.I | re.S,
    )
    value = re.sub(
        r"<style.*?</style>",
        " ",
        value,
        flags=re.I | re.S,
    )
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)

    return re.sub(r"\s+", " ", value).strip()


def normalize_text(value: Any) -> str:
    """Normalize text for consistent matching."""

    if value is None:
        return ""

    value = str(value).lower()
    value = re.sub(r"[^a-z0-9.+#\s-]", " ", value)

    return re.sub(r"\s+", " ", value).strip()


def normalize_tags(value: Any) -> List[str]:
    """Normalize API tags into a list of strings."""

    if not isinstance(value, list):
        return []

    result = []

    for item in value:
        if isinstance(item, str):
            result.append(item.strip())

        elif isinstance(item, dict):
            name = item.get("name") or item.get("title")
            if name:
                result.append(str(name).strip())

    return [item for item in result if item]


def country_aliases(location: str) -> List[str]:
    """Return known aliases for a requested country."""

    normalized = normalize_text(location)

    for country, aliases in COUNTRY_ALIASES.items():
        if normalized == country or normalized in aliases:
            return aliases

    return [normalized] if normalized else []


def is_india_search(location: str) -> bool:
    return normalize_text(location) in ("india", "indian")


def normalize_location(value: Any) -> str:
    """Convert provider-specific location values into text."""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, dict):
        parts = [
            value.get("city"),
            value.get("state"),
            value.get("country"),
            value.get("name"),
        ]

        return ", ".join(
            str(part).strip()
            for part in parts
            if part
        )

    return "Not specified"


# ---------------------------------------------------------
# Remote eligibility
# ---------------------------------------------------------

def explicitly_remote_eligible(
    job: Dict[str, Any],
    requested_location: str,
) -> bool:
    """Check whether a remote job explicitly permits the country."""

    aliases = country_aliases(requested_location)

    if not aliases:
        return True

    skills = job.get("required_skills", [])
    if not isinstance(skills, list):
        skills = []

    text = normalize_text(
        " ".join([
            str(job.get("title", "")),
            str(job.get("description", "")),
            " ".join(str(skill) for skill in skills),
        ])
    )

    for country in aliases:
        escaped = re.escape(country)

        patterns = [
            rf"\bremote\s+(?:work\s+)?in\s+{escaped}\b",
            rf"\bremote\s+(?:work\s+)?from\s+{escaped}\b",
            rf"\b{escaped}\s+remote\b",
            rf"\bremote\s*[-,]\s*{escaped}\b",
            rf"\b(?:based|located)\s+in\s+{escaped}\b",
            rf"\b{escaped}[- ]based\b",
            rf"\bwork\s+from\s+{escaped}\b",
            rf"\banywhere\s+in\s+{escaped}\b",
            rf"\b(?:eligible|open)\s+to\s+(?:applicants|candidates|employees)\s+in\s+{escaped}\b",
        ]

        if any(re.search(pattern, text) for pattern in patterns):
            return True

    return False


# ---------------------------------------------------------
# Backward-compatible matching function
# ---------------------------------------------------------

def job_matches(
    job: Dict[str, Any],
    query: str,
    location: str = "",
) -> bool:
    """Apply keyword and location filtering."""

    if not isinstance(job, dict):
        return False

    title = normalize_text(job.get("title", ""))
    company = normalize_text(job.get("company", ""))
    description = normalize_text(job.get("description", ""))

    required_skills = job.get("required_skills", [])
    if not isinstance(required_skills, list):
        required_skills = []

    skills = normalize_text(
        " ".join(str(skill) for skill in required_skills)
    )

    searchable = " ".join([
        title,
        company,
        description,
        skills,
    ])

    query_terms = [
        term
        for term in normalize_text(query).split()
        if len(term) > 1
    ]

    query_match = (
        not query_terms
        or all(term in searchable for term in query_terms)
    )

    if not query_match:
        return False

    requested_location = normalize_text(location)
    actual_location = normalize_text(
        job.get("location", "")
    )

    if not requested_location:
        return True

    location_terms = requested_location.split()

    direct_match = all(
        term in actual_location
        for term in location_terms
    )

    if direct_match:
        return True

    is_remote = (
        job.get("remote", False)
        or "remote" in actual_location
    )

    if is_remote:
        return explicitly_remote_eligible(job, location)

    return False


# ---------------------------------------------------------
# Strict role matching
# ---------------------------------------------------------

def role_matches(
    job: Dict[str, Any],
    query: str,
) -> bool:
    """Require evidence for the requested specialization and role family.

    Generic words such as "developer" and "engineer" establish the kind of
    posting, but are not sufficient evidence for a specialization. For
    example, a "Senior Platform Engineer" is not a direct match for
    "Backend Developer" unless backend is also evidenced by the title or
    a genuine, non-role-label skill tag.
    """
    if not isinstance(job, dict):
        return False

    query_tokens = _role_match_tokens(query)
    if not query_tokens:
        return True

    title_tokens = set(_role_match_tokens(job.get("title", "")))
    raw_skills = job.get("required_skills", [])
    if not isinstance(raw_skills, list):
        raw_skills = []

    # Providers sometimes place labels such as "Backend Developer" in the
    # skills field. Do not let those labels alone prove an exact role match.
    usable_skills = [skill for skill in raw_skills if not _is_role_label(skill)]
    skill_tokens = set(_role_match_tokens(" ".join(map(str, usable_skills))))
    evidence_tokens = title_tokens | skill_tokens

    # A developer/engineering search must still have a relevant role word
    # in the actual job title (not merely in a provider tag).
    requested_role_family = any(
        token in ROLE_ANCHORS for token in query_tokens
    )
    if requested_role_family and not (title_tokens & ROLE_ANCHORS):
        return False

    # Specialization terms must be evidenced in the title or real skill tags.
    # This prevents generic Engineer/Developer jobs from being promoted to
    # direct matches for Backend, Frontend, Python, Java, and similar roles.
    required_terms = [
        token for token in query_tokens
        if token not in GENERIC_ROLE_WORDS
    ]
    return all(term in evidence_tokens for term in required_terms)


def related_role_matches(
    job: Dict[str, Any],
    query: str,
) -> bool:
    """Identify adjacent developer/engineering listings, never direct ones."""
    if not isinstance(job, dict):
        return False

    query_tokens = _role_match_tokens(query)
    if not any(token in ROLE_ANCHORS for token in query_tokens):
        return False

    title_tokens = set(_role_match_tokens(job.get("title", "")))
    if not (title_tokens & ROLE_ANCHORS):
        return False

    return not role_matches(job, query)


# ---------------------------------------------------------
# Job normalization
# ---------------------------------------------------------

def normalize_arbeitnow_job(
    job: Dict[str, Any],
) -> Dict[str, Any]:
    """Normalize an Arbeitnow listing."""

    tags = normalize_tags(job.get("tags"))
    job_types = normalize_tags(job.get("job_types"))

    created_at = job.get("created_at")
    posted_date = None

    if isinstance(created_at, (int, float)):
        posted_date = time.strftime(
            "%Y-%m-%d",
            time.gmtime(created_at),
        )
    elif isinstance(created_at, str):
        posted_date = created_at

    return {
        "id": str(
            job.get("slug")
            or job.get("id")
            or job.get("url")
            or ""
        ),
        "title": str(
            job.get("title") or "Unknown title"
        ).strip(),
        "company": str(
            job.get("company_name")
            or job.get("company")
            or "Unknown company"
        ).strip(),
        "location": normalize_location(job.get("location")),
        "description": clean_html(job.get("description")),
        "required_skills": tags,
        "employment_type": ", ".join(job_types) or None,
        "remote": bool(job.get("remote", False)),
        "salary_min": None,
        "salary_max": None,
        "salary_currency": None,
        "salary_period": None,
        "experience_level": None,
        "source": "Arbeitnow",
        "source_url": job.get("url"),
        "posted_date": posted_date,
    }


def normalize_jobsforce_job(
    job: Dict[str, Any],
) -> Dict[str, Any]:
    """Normalize a JobsForce India listing."""

    location = normalize_location(job.get("location"))

    skills = normalize_tags(
        job.get("required_skills")
        or job.get("skills")
    )

    salary = job.get("salary") or {}
    if not isinstance(salary, dict):
        salary = {}

    experience_value = job.get("experience")
    experience = experience_value if isinstance(experience_value, dict) else {}
    parsed_min, parsed_max = parse_experience_years(experience_value)

    work_mode = str(job.get("work_mode") or "").strip()

    remote = (
        "remote" in work_mode.lower()
        or bool(
            isinstance(job.get("location"), dict)
            and job["location"].get("remote")
        )
    )

    # JobsForce may return hiring as a dictionary.
    # Do not display the raw dictionary in the dashboard.
    hiring = job.get("hiring") or {}

    if isinstance(hiring, dict):
        employer = hiring.get("employer")

        if (
            isinstance(employer, str)
            and employer.strip()
            and employer.strip().lower() != "confidential"
        ):
            company = employer.strip()
        else:
            company = (
                hiring.get("display")
                or "Confidential employer"
            )
            if not isinstance(company, str):
                company = "Confidential employer"
    else:
        company = str(
            hiring
            or job.get("company")
            or "Confidential employer"
        ).strip()

    return {
        "id": str(job.get("id") or job.get("url") or ""),
        "title": str(
            job.get("title") or "Unknown title"
        ).strip(),
        "company": company,
        "location": location,
        "description": clean_html(
            job.get("summary") or job.get("description")
        ),
        "required_skills": skills,
        "category": job.get("category"),
        "work_mode": work_mode or None,
        "employment_type": job.get("job_type"),
        "remote": remote,
        "salary_min": salary.get("min"),
        "salary_max": salary.get("max"),
        "salary_currency": salary.get("currency"),
        "salary_period": salary.get("period"),
        "experience_level": experience.get("label"),
        "experience_min_years": (
            experience.get("min_years")
            if experience.get("min_years") is not None
            else parsed_min
        ),
        "experience_max_years": (
            experience.get("max_years")
            if experience.get("max_years") is not None
            else parsed_max
        ),
        "fresher_friendly": experience.get("fresher_friendly"),
        "source": "JobsForce India",
        "source_url": job.get("apply_url") or job.get("url"),
        "posted_date": job.get("posted_date"),
    }


def parse_experience_years(value: Any) -> tuple[Optional[float], Optional[float]]:
    """Convert provider experience text into numeric minimum/maximum years.

    Examples: 8, "8 - 12", "1 to 3 years", "up to 2 years", "5+".
    Unknown values remain (None, None); they are never guessed.
    """
    if value is None or value == "":
        return None, None

    if isinstance(value, dict):
        minimum = value.get("min_years", value.get("minimum"))
        maximum = value.get("max_years", value.get("maximum"))
        try:
            min_value = float(minimum) if minimum is not None else None
            max_value = float(maximum) if maximum is not None else None
            if min_value is not None or max_value is not None:
                return min_value, max_value
        except (TypeError, ValueError):
            return None, None
        value = value.get("label") or value.get("value") or ""

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        years = float(value)
        return years, years

    text = normalize_text(value)
    if not text:
        return None, None

    if any(token in text for token in ("fresher", "no experience", "entry level", "intern")):
        return 0.0, 1.0

    numbers = re.findall(r"\d+(?:\.\d+)?", text)
    if not numbers:
        return None, None

    values = [float(number) for number in numbers[:2]]

    if "up to" in text or "upto" in text or "less than" in text:
        return 0.0, values[0]
    if any(token in text for token in ("more than", "over ", "above ")) or "+" in text:
        return values[0], 100.0
    if len(values) >= 2:
        return min(values[0], values[1]), max(values[0], values[1])
    return values[0], values[0]


def parse_lakh_salary(value: Any) -> tuple[Optional[float], Optional[float]]:
    """Convert Youth4work salary values (lakhs per year) to INR/year."""
    if value in (None, ""):
        return None, None

    numbers = re.findall(r"\d+(?:\.\d+)?", str(value).replace(",", ""))
    if not numbers:
        return None, None

    amounts = [float(number) * 100000 for number in numbers[:2]]
    if len(amounts) == 1:
        return amounts[0], amounts[0]
    return min(amounts), max(amounts)


def normalize_youth4work_job(job: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a Youth4work India job into the common job schema."""
    skills_value = job.get("skills") or job.get("requiredSkills") or []
    if isinstance(skills_value, str):
        skills = [item.strip() for item in re.split(r"[,;|]", skills_value) if item.strip()]
    else:
        skills = normalize_tags(skills_value)

    salary_min, salary_max = parse_lakh_salary(
        job.get("salaryLakhsPerYear") or job.get("salary")
    )
    city = str(job.get("city") or job.get("location") or "India").strip()
    if "india" not in normalize_text(city):
        city = f"{city}, India" if city else "India"

    experience = job.get("experienceYears")
    if experience in (None, ""):
        experience = job.get("experience")
    experience_min, experience_max = parse_experience_years(experience)

    return {
        "id": str(job.get("id") or job.get("job_id") or job.get("url") or ""),
        "title": str(job.get("title") or "Unknown title").strip(),
        "company": str(job.get("company") or job.get("companyName") or "Not disclosed").strip(),
        "location": city,
        "description": clean_html(job.get("description") or job.get("summary")),
        "required_skills": skills,
        "employment_type": job.get("type") or job.get("jobType"),
        "remote": str(job.get("type") or "").lower() in {"work-from-home", "remote"},
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": "INR" if salary_min is not None else None,
        "salary_period": "yearly" if salary_min is not None else None,
        "experience_level": experience,
        "experience_min_years": experience_min,
        "experience_max_years": experience_max,
        "source": "Youth4work",
        "source_url": job.get("url") or job.get("jobUrl"),
        "posted_date": job.get("posted") or job.get("postedDate"),
    }


# ---------------------------------------------------------
# HTTP request helper
# ---------------------------------------------------------

def request_json(
    session: requests.Session,
    url: str,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Make a request with retries and validate JSON."""

    last_error = None

    for attempt in range(MAX_RETRIES):
        try:
            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()
            payload = response.json()

            if not isinstance(payload, dict):
                raise RuntimeError(
                    "Job provider returned an unexpected response."
                )

            return payload

        except (requests.RequestException, ValueError) as exc:
            last_error = exc

            logger.warning(
                "Request failed, attempt %s/%s: %s",
                attempt + 1,
                MAX_RETRIES,
                exc,
            )

            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)

    raise RuntimeError(
        f"Job provider request failed: {last_error}"
    )


def fetch_youth4work(
    query: str,
    max_pages: int = MAX_PAGES,
    city: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch India job listings from Youth4work's public no-key API."""
    session = requests.Session()
    session.headers.update({
        "User-Agent": "TalentMarketScout/1.0",
        "Accept": "application/json",
        "Content-Type": "application/json",
    })
    all_jobs: List[Dict[str, Any]] = []
    try:
        for page in range(1, max_pages + 1):
            body: Dict[str, Any] = {"query": query, "page": page}
            if city:
                body["city"] = city

            last_error = None
            payload = None
            for attempt in range(MAX_RETRIES):
                try:
                    response = session.post(
                        YOUTH4WORK_API_URL,
                        json=body,
                        timeout=REQUEST_TIMEOUT,
                    )
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise RuntimeError("Youth4work returned an unexpected response.")
                    break
                except (requests.RequestException, ValueError) as exc:
                    last_error = exc
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(2 ** attempt)
            if payload is None:
                raise RuntimeError(f"Youth4work request failed: {last_error}")
            if payload.get("error"):
                raise RuntimeError(str(payload["error"]))

            page_jobs = payload.get("results") or payload.get("jobs") or payload.get("data") or []
            if isinstance(page_jobs, dict):
                page_jobs = page_jobs.get("results") or page_jobs.get("jobs") or []
            if not isinstance(page_jobs, list):
                raise RuntimeError("Youth4work returned an unexpected jobs format.")
            all_jobs.extend(job for job in page_jobs if isinstance(job, dict))
            if not page_jobs or payload.get("hasMore") is False or payload.get("has_more") is False:
                break
    finally:
        session.close()
    return all_jobs


# ---------------------------------------------------------
# JobsForce India API
# ---------------------------------------------------------

def fetch_jobsforce(
    query: str,
    max_pages: int = MAX_PAGES,
) -> List[Dict[str, Any]]:
    """Fetch Indian job listings from JobsForce India."""

    session = requests.Session()

    session.headers.update({
        "User-Agent": "TalentMarketScout/1.0",
        "Accept": "application/json",
    })

    all_jobs = []

    try:
        for page in range(1, max_pages + 1):
            payload = request_json(
                session,
                JOBSFORCE_API_URL,
                params={
                    "q": query,
                    "per_page": JOBSFORCE_PER_PAGE,
                    "page": page,
                },
            )

            page_jobs = (
                payload.get("jobs")
                or payload.get("results")
                or payload.get("data")
                or []
            )

            if isinstance(page_jobs, dict):
                page_jobs = (
                    page_jobs.get("jobs")
                    or page_jobs.get("results")
                    or []
                )

            if not isinstance(page_jobs, list):
                raise RuntimeError(
                    "JobsForce returned an unexpected jobs format."
                )

            all_jobs.extend(
                job for job in page_jobs
                if isinstance(job, dict)
            )

            has_more = payload.get("has_more")
            next_page = payload.get("next_page")

            if has_more is False or not next_page:
                break

    finally:
        session.close()

    return all_jobs


# ---------------------------------------------------------
# Arbeitnow API
# ---------------------------------------------------------

def fetch_arbeitnow(
    max_pages: int = MAX_PAGES,
) -> List[Dict[str, Any]]:
    """Fetch international jobs from Arbeitnow."""

    session = requests.Session()

    session.headers.update({
        "User-Agent": "TalentMarketScout/1.0",
        "Accept": "application/json",
    })

    all_jobs = []

    try:
        for page in range(1, max_pages + 1):
            payload = request_json(
                session,
                ARBEITNOW_API_URL,
                params={"page": page},
            )

            page_jobs = payload.get("data", [])

            if not isinstance(page_jobs, list):
                raise RuntimeError(
                    "Arbeitnow returned an unexpected jobs format."
                )

            all_jobs.extend(
                job for job in page_jobs
                if isinstance(job, dict)
            )

            links = payload.get("links", {})

            if (
                not isinstance(links, dict)
                or not links.get("next")
            ):
                break

    finally:
        session.close()

    return all_jobs


# ---------------------------------------------------------
# Deduplication
# ---------------------------------------------------------

def deduplicate_jobs(
    jobs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Remove duplicate postings."""

    unique = {}

    for job in jobs:
        if not isinstance(job, dict):
            continue

        source_url = job.get("source_url")

        if source_url:
            key = normalize_text(source_url)

        elif job.get("id"):
            key = (
                str(job.get("source", ""))
                + "|"
                + str(job.get("id"))
            )

        else:
            key = "|".join([
                normalize_text(job.get("title", "")),
                normalize_text(job.get("company", "")),
                normalize_text(job.get("location", "")),
            ])

        if key and key not in unique:
            unique[key] = job

    return list(unique.values())


# ---------------------------------------------------------
# Main search tool
# ---------------------------------------------------------

@tool
def search_jobs(
    query: str,
    location: str = "",
    max_pages: int = 2,
    limit: int = 100,
) -> Dict[str, Any]:
    """
    Search real job postings using public providers.

    Args:
        query: Job title or skill keywords.
        location: Desired location, such as India or Germany.
        max_pages: Number of pages to fetch.
        limit: Maximum number of matching jobs.

    Returns:
        Normalized jobs, counts, sources and limitations.
    """

    max_pages = max(
        1,
        min(int(max_pages), MAX_PAGES),
    )

    limit = max(
        1,
        min(int(limit), 200),
    )

    provider_errors = []
    raw_jobs = []
    sources_used = []

    # Use the provider best suited to the requested geography.
    # Arbeitnow is primarily European/international and should not inflate
    # India-specific search totals.
    if is_india_search(location):
        # Youth4work is the primary India source: its public API accepts
        # skill/title queries and returns live Indian job listings.
        try:
            youth_jobs = fetch_youth4work(query, max_pages=max_pages)
            raw_jobs.extend(normalize_youth4work_job(job) for job in youth_jobs)
            sources_used.append("Youth4work")
        except Exception as exc:
            logger.exception("Youth4work search failed")
            provider_errors.append(f"Youth4work: {exc}")

        # Keep JobsForce as a second India source for additional context.
        try:
            india_jobs = fetch_jobsforce(query, max_pages=max_pages)
            raw_jobs.extend(normalize_jobsforce_job(job) for job in india_jobs)
            sources_used.append("JobsForce India")
        except Exception as exc:
            logger.exception("JobsForce India search failed")
            provider_errors.append(f"JobsForce India: {exc}")
    else:
        try:
            arbeitnow_jobs = fetch_arbeitnow(
                max_pages=max_pages,
            )
            raw_jobs.extend(
                normalize_arbeitnow_job(job)
                for job in arbeitnow_jobs
            )
            sources_used.append("Arbeitnow")
        except Exception as exc:
            logger.exception("Arbeitnow search failed")
            provider_errors.append(f"Arbeitnow: {exc}")

    try:
        fetched_unique_jobs = deduplicate_jobs(raw_jobs)

        # Apply geography before calculating the usable unique-job count.
        location_eligible_jobs = [
            job for job in fetched_unique_jobs
            if job_matches(job, "", location)
        ]

        # Direct matches require role/skill evidence in title or
        # explicitly listed skills. Generic summaries are not enough.
        matched_jobs = [
            job for job in location_eligible_jobs
            if role_matches(job, query)
        ]

        # Adjacent role-family listings are shown separately.
        related_jobs = [
            job for job in location_eligible_jobs
            if related_role_matches(job, query)
        ]

        if is_india_search(location):

            def is_india_listing(job: Dict[str, Any]) -> bool:
                if job.get("source") == "JobsForce India":
                    return "india" in normalize_text(
                        job.get("location", "")
                    )

                return job_matches(job, "", location)

            matched_jobs = [
                job for job in matched_jobs
                if is_india_listing(job)
            ]

            related_jobs = [
                job for job in related_jobs
                if is_india_listing(job)
            ]

        matched_jobs = matched_jobs[:limit]
        related_jobs = related_jobs[:limit]

        success = bool(sources_used)

        result_status = (
            "matched"
            if matched_jobs
            else "related_only"
            if related_jobs
            else "no_matches"
            if success
            else "provider_error"
        )

        if is_india_search(location):
            coverage_note = (
                "India searches use Youth4work and JobsForce India. "
                "Youth4work is a public India-focused source; JobsForce "
                "adds supplementary listings. Direct matches require "
                "explicit role/skill evidence. Related jobs are kept "
                "separate, and provider coverage may be incomplete."
            )
        else:
            coverage_note = (
                "International searches use Arbeitnow. Its "
                "coverage is primarily European and remote. Direct "
                "matches require explicit role/skill evidence. "
                "Adjacent role family listings are reported separately. "
                "Results are not a complete global job-market sample."
            )

        return {
            "success": success,
            "result_status": result_status,
            "source": ", ".join(sources_used) or "None",
            "sources": sources_used,
            "coverage_note": coverage_note,
            "query": query,
            "location": location,
            "raw_jobs_count": len(raw_jobs),
            "unique_jobs_count": len(location_eligible_jobs),
            "fetched_unique_jobs_count": len(fetched_unique_jobs),
            "matched_jobs_count": len(matched_jobs),
            "related_jobs_count": len(related_jobs),
            "jobs": matched_jobs,
            "related_jobs": related_jobs,
            "salary_data_note": (
                "Salary information is provider-dependent. "
                "Missing salary values are kept as null. Salary data "
                "from related jobs must not be presented as compensation "
                "for the exact requested role."
            ),
            "provider_errors": provider_errors,
            "error": (
                "; ".join(provider_errors)
                if not success
                else None
            ),
        }

    except Exception as exc:
        logger.exception("Job search failed")

        return {
            "success": False,
            "result_status": "provider_error",
            "source": ", ".join(sources_used) or "None",
            "sources": sources_used,
            "query": query,
            "location": location,
            "raw_jobs_count": len(raw_jobs),
            "unique_jobs_count": 0,
            "fetched_unique_jobs_count": 0,
            "matched_jobs_count": 0,
            "related_jobs_count": 0,
            "jobs": [],
            "related_jobs": [],
            "coverage_note": (
                "The job search could not be completed."
            ),
            "salary_data_note": (
                "Salary information is unavailable because "
                "the search failed."
            ),
            "provider_errors": provider_errors,
            "error": str(exc),
        }
