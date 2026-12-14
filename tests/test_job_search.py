
from tools.job_search import job_matches, parse_experience_years, normalize_youth4work_job


def test_generic_remote_job_not_accepted_for_india():
    job = {
        "title": "Python Developer",
        "location": "Remote",
        "description": "Remote position. Python developer.",
        "tags": ["Python"],
    }

    assert job_matches(job, "Python Developer", "India") is False


def test_explicit_india_remote_job_is_accepted():
    job = {
        "title": "Python Developer",
        "location": "Remote - India",
        "description": "Work remotely from India.",
        "tags": ["Python"],
    }

    assert job_matches(job, "Python Developer", "India") is True


def test_matching_india_location_is_accepted():
    job = {
        "title": "Python Developer",
        "location": "Bengaluru, India",
        "description": "Python backend development.",
        "tags": ["Python"],
    }

    assert job_matches(job, "Python Developer", "India") is True


def test_wrong_country_is_rejected():
    job = {
        "title": "Python Developer",
        "location": "Berlin, Germany",
        "description": "Python backend development.",
        "tags": ["Python"],
    }

    assert job_matches(job, "Python Developer", "India") is False


def test_wrong_role_is_rejected():
    job = {
        "title": "Frontend Developer",
        "location": "Bengaluru, India",
        "description": "React and JavaScript development.",
        "tags": ["React", "JavaScript"],
    }

    assert job_matches(job, "Python Developer", "India") is False



def test_parse_youth4work_experience_range():
    assert parse_experience_years("8 - 12") == (8.0, 12.0)


def test_parse_experience_up_to_range():
    assert parse_experience_years("Up to 2 years") == (0.0, 2.0)


def test_parse_experience_plus_range():
    assert parse_experience_years("5+ years") == (5.0, 100.0)


def test_youth4work_normalizer_adds_numeric_experience_fields():
    job = normalize_youth4work_job({
        "id": 123,
        "title": "Python Developer",
        "company": "Example Ltd",
        "city": "Bangalore",
        "experienceYears": "8 - 12",
        "skills": "Python, Django",
        "url": "https://example.com/job/123",
    })
    assert job["experience_min_years"] == 8.0
    assert job["experience_max_years"] == 12.0
