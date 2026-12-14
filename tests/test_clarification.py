"""Tests for the Talent Market Scout clarification workflow.

These tests do not call external job APIs. The graph pauses at the search-plan
approval interrupt, before any provider request is made.
"""

import uuid

from langgraph.types import Command

from agent.graph import (
    build_clarification_questions,
    build_graph,
    clarify_request,
    route_after_validation,
    validate_request,
)


def test_specific_role_and_location_need_no_clarification():
    questions = build_clarification_questions({
        "target_role": "Python Developer",
        "target_location": "India",
    })

    assert questions == []


def test_generic_developer_role_requires_specialization():
    questions = build_clarification_questions({
        "target_role": "Developer",
        "target_location": "India",
    })

    assert len(questions) == 1
    assert questions[0]["field"] == "target_role"
    assert "specialization" in questions[0]["question"].lower()


def test_missing_role_and_location_generate_two_questions():
    questions = build_clarification_questions({
        "target_role": "",
        "target_location": "",
    })

    assert [question["field"] for question in questions] == [
        "target_role",
        "target_location",
    ]


def test_validate_request_routes_ambiguous_request_to_clarification():
    state = {
        "request": {
            "target_role": "Software Engineer",
            "target_location": "India",
        },
        "clarification_completed": False,
    }

    result = validate_request(state)
    routed_state = {**state, **result}

    assert result["is_request_clear"] is False
    assert route_after_validation(routed_state) == "clarify_request"


def test_clarify_request_saves_user_answers(monkeypatch):
    import agent.graph as graph_module

    questions = [
        {
            "field": "target_role",
            "question": "Which specialization?",
            "placeholder": "Backend Developer",
            "required": True,
        }
    ]
    monkeypatch.setattr(
        graph_module,
        "interrupt",
        lambda _payload: {"target_role": "Backend Developer"},
    )

    result = clarify_request({
        "request": {
            "target_role": "Developer",
            "target_location": "India",
        },
        "clarification_questions": questions,
        "clarification_answers": {},
        "questions_asked": [],
    })

    assert result["request"]["target_role"] == "Backend Developer"
    assert result["clarification_answers"] == {
        "target_role": "Backend Developer"
    }
    assert result["clarification_completed"] is True
    assert result["questions_asked"] == questions


def test_clear_request_skips_clarification_and_pauses_for_plan_approval():
    graph = build_graph()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}

    result = graph.invoke(
        {
            "request": {
                "target_role": "Python Developer",
                "target_location": "India",
                "experience_level": "Any",
                "target_job_count": 20,
            },
            "clarification_completed": False,
        },
        config=config,
    )

    interruptions = result.get("__interrupt__", [])
    assert interruptions
    assert interruptions[0].value["type"] == "search_plan_approval"


def test_ambiguous_request_pauses_then_resumes_with_user_answer():
    graph = build_graph()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}

    first_result = graph.invoke(
        {
            "request": {
                "target_role": "Developer",
                "target_location": "India",
                "experience_level": "Any",
                "target_job_count": 20,
            },
            "clarification_completed": False,
            "clarification_answers": {},
            "questions_asked": [],
        },
        config=config,
    )

    first_interruptions = first_result.get("__interrupt__", [])
    assert first_interruptions
    assert first_interruptions[0].value["type"] == "request_clarification"
    assert first_interruptions[0].value["questions"][0]["field"] == "target_role"

    resumed_result = graph.invoke(
        Command(resume={"target_role": "Backend Developer"}),
        config=config,
    )

    second_interruptions = resumed_result.get("__interrupt__", [])
    assert second_interruptions
    assert second_interruptions[0].value["type"] == "search_plan_approval"
    assert resumed_result["request"]["target_role"] == "Backend Developer"
    assert resumed_result["clarification_answers"]["target_role"] == "Backend Developer"
    assert resumed_result["clarification_completed"] is True
