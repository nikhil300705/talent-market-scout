
from analysis.scorer import analyze_market


def sample_jobs():
    return [
        {
            "title": "Python Developer",
            "company": "Tech Alpha",
            "location": "Bengaluru, India",
            "description": "Python Django REST API SQL AWS",
            "required_skills": ["Python", "Django", "SQL"],
            "salary_min": 600000,
            "salary_max": 1000000,
            "salary_currency": "INR",
            "salary_period": "year",
            "source": "Test Source",
        },
        {
            "title": "Senior Python Developer",
            "company": "Tech Beta",
            "location": "Hyderabad, India",
            "description": "Python FastAPI PostgreSQL Docker",
            "required_skills": ["Python", "FastAPI", "PostgreSQL"],
            "salary_min": 800000,
            "salary_max": 1200000,
            "salary_currency": "INR",
            "salary_period": "year",
            "source": "Test Source",
        },
        {
            "title": "Backend Developer",
            "company": "Tech Alpha",
            "location": "Remote",
            "description": "Python Flask SQL Git",
            "required_skills": ["Python", "Flask", "SQL"],
            "salary_min": None,
            "salary_max": None,
            "salary_currency": None,
            "salary_period": None,
            "source": "Test Source",
        },
    ]


def test_analyze_market_returns_all_sections():
    result = analyze_market(
        sample_jobs(),
        "Python Developer",
        "India",
    )

    assert "demand" in result
    assert "compensation" in result
    assert "skills" in result
    assert "employers" in result
    assert "limitations" in result


def test_total_jobs_are_counted():
    result = analyze_market(
        sample_jobs(),
        "Python Developer",
        "India",
    )

    assert result["total_jobs_analyzed"] == 3
    assert result["demand"]["total_postings"] == 3


def test_demand_is_low_for_small_sample():
    result = analyze_market(
        sample_jobs(),
        "Python Developer",
        "India",
    )

    assert result["demand"]["demand_level"] == "Low"


def test_salary_is_calculated_without_missing_values():
    result = analyze_market(
        sample_jobs(),
        "Python Developer",
        "India",
    )

    compensation = result["compensation"]

    assert compensation["postings_with_salary"] == 2
    assert compensation["currency"] == "INR"
    assert compensation["minimum_salary"] == 800000
    assert compensation["maximum_salary"] == 1000000
    assert compensation["median_salary"] == 900000

def test_missing_salary_does_not_crash_analysis():
    jobs = [
        {
            "title": "Python Developer",
            "company": "Example Ltd",
            "location": "India",
            "description": "Python developer",
            "salary_min": None,
            "salary_max": None,
            "salary_currency": None,
            "salary_period": None,
        }
    ]

    result = analyze_market(
        jobs,
        "Python Developer",
        "India",
    )

    assert result["compensation"]["postings_with_salary"] == 0
    assert result["compensation"]["median_salary"] is None


def test_skills_are_extracted():
    result = analyze_market(
        sample_jobs(),
        "Python Developer",
        "India",
    )

    skills = [
        item["skill"]
        for item in result["skills"]["top_skills"]
    ]

    assert "Python" in skills
    assert "SQL" in skills


def test_employers_are_grouped():
    result = analyze_market(
        sample_jobs(),
        "Python Developer",
        "India",
    )

    employers = {
        item["company"]: item["posting_count"]
        for item in result["employers"]["employers"]
    }

    assert employers["Tech Alpha"] == 2
    assert employers["Tech Beta"] == 1


def test_empty_dataset_is_handled():
    result = analyze_market(
        [],
        "Python Developer",
        "India",
    )

    assert result["total_jobs_analyzed"] == 0
    assert result["demand"]["demand_level"] == "Insufficient Data"
    assert result["compensation"]["postings_with_salary"] == 0
    assert result["skills"]["top_skills"] == []
    assert result["employers"]["employers"] == []


def test_invalid_jobs_are_ignored():
    jobs = [
        {},
        {
            "title": "",
            "company": "Example",
        },
        {
            "title": "Python Developer",
            "company": "Valid Company",
            "description": "Python SQL",
        },
    ]

    result = analyze_market(
        jobs,
        "Python Developer",
        "India",
    )

    assert result["total_jobs_analyzed"] == 1
