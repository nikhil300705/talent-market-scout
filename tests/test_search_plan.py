from agent.graph import create_search_plan


def test_python_role_generates_targeted_search_variants():
    state = {
        "request": {
            "target_role": "Python Developer",
            "target_location": "India",
            "experience_level": "Any",
        },
        "target_job_count": 20,
    }

    result = create_search_plan(state)
    queries = result["search_queries"]

    assert queries[0] == "Python Developer"
    assert "Python Backend Developer" in queries
    assert "Python Software Engineer" in queries
    assert "Python Django Developer" in queries
    assert "Python FastAPI Developer" in queries
    assert len(queries) <= 7


def test_non_python_role_keeps_primary_query():
    state = {
        "request": {
            "target_role": "Frontend Developer",
            "target_location": "India",
            "experience_level": "Any",
        },
        "target_job_count": 20,
    }

    result = create_search_plan(state)

    assert result["search_queries"] == ["Frontend Developer"]