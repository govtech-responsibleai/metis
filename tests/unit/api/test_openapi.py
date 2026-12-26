"""The generated OpenAPI document for the versioned Interview lifecycle."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient

from metis.api.main import create_app
from metis.api.store import Store
from metis.wizard import (
    InterviewEndRequest,
    InterviewFailure,
    InterviewStartRequest,
    InterviewSuccess,
    InterviewTurnRequest,
)
from tests.fixtures.api._shared import database_url, scripted_interview_handler

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(scope="module")
def document(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """The OpenAPI document that the API serves, fetched once for every test in this module.

    The document does not depend on the store or on the requests before it, and each test only
    reads it. One fetch saves the time that FastAPI takes to build the document for a new app.
    """
    project_dir = tmp_path_factory.mktemp("project")
    store = Store(database_url(project_dir), project_dir)
    app = create_app(interview_handler=scripted_interview_handler(), store=store)
    yield TestClient(app).get("/openapi.json").json()
    store.close()


def test_the_route_table_is_exactly_the_documented_routes(
    document: dict[str, Any],
) -> None:
    paths = document["paths"]

    assert set(paths) == {
        "/health",
        "/api/v1/graders",
        "/api/v1/models",
        "/api/v1/targets",
        "/api/v1/targets/{target_id}",
        "/api/v1/targets/{target_id}/interview",
        "/api/v1/targets/{target_id}/interview/files/{name}",
        "/api/v1/targets/{target_id}/specification",
        "/api/v1/wizard/config",
        "/api/v1/wizard/connection",
        "/api/v1/wizard/connection/check",
        "/api/v1/wizard/documents/extract",
        "/api/v1/wizard/package",
        "/api/v1/wizard/interview/start",
        "/api/v1/wizard/interview/turn",
        "/api/v1/wizard/interview/end",
        "/api/v1/wizard/compile",
        "/api/v1/insights/{experiment_id}/report",
        "/api/v1/insights/{experiment_id}/report.html",
        "/api/v1/engine/experiments",
        "/api/v1/engine/simulate",
        "/api/v1/engine/simulate/{experiment_id}/resume",
        "/api/v1/engine/evaluate/{experiment_id}",
        "/api/v1/engine/evaluate/{experiment_id}/resume",
        "/api/v1/engine/{experiment_id}/stop",
        "/api/v1/engine/{experiment_id}",
        "/api/v1/engine/{experiment_id}/events",
        "/api/v1/doctor",
        "/api/v1/workshop/env",
        "/api/v1/users",
        "/api/v1/users/{username}",
        "/api/v1/users/{username}/password",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
    }


def test_grader_route_documents_success_and_internal_error(
    document: dict[str, Any],
) -> None:
    responses = document["paths"]["/api/v1/graders"]["get"]["responses"]
    assert {"200", "500"} <= set(responses)


def test_each_interview_route_documents_its_service_statuses(
    document: dict[str, Any],
) -> None:
    paths = document["paths"]
    for path in (
        "/api/v1/wizard/interview/start",
        "/api/v1/wizard/interview/turn",
        "/api/v1/wizard/interview/end",
    ):
        responses = paths[path]["post"]["responses"]
        assert {"200", "400", "422", "500", "503"}.issubset(responses)

    compile_responses = paths["/api/v1/wizard/compile"]["post"]["responses"]
    assert {"200", "400", "422", "500"}.issubset(compile_responses)


def test_each_route_has_a_tag_and_each_described_tag_has_routes(
    document: dict[str, Any],
) -> None:
    operations = [op for path in document["paths"].values() for op in path.values()]
    used = {tag for op in operations for tag in op.get("tags", [])}
    described = {tag["name"] for tag in document["tags"]}

    assert all(op.get("tags") for op in operations)
    assert described <= used


def test_wizard_tag_explains_the_client_held_state_loop(
    document: dict[str, Any],
) -> None:
    wizard = next(tag for tag in document["tags"] if tag["name"] == "wizard")

    assert "save the complete returned state" in wizard["description"].lower()
    assert "matching request id" in wizard["description"].lower()


def test_lifecycle_request_examples_are_named_and_schema_valid(
    document: dict[str, Any],
) -> None:
    paths = document["paths"]

    start_examples = paths["/api/v1/wizard/interview/start"]["post"]["requestBody"][
        "content"
    ]["application/json"]["examples"]
    assert set(start_examples) == {"research_assistant"}
    InterviewStartRequest.model_validate(start_examples["research_assistant"]["value"])

    turn_examples = paths["/api/v1/wizard/interview/turn"]["post"]["requestBody"][
        "content"
    ]["application/json"]["examples"]
    assert set(turn_examples) == {"chat", "choice", "form"}
    for name, example in turn_examples.items():
        request = InterviewTurnRequest.model_validate(example["value"])
        assert request.state.pending is not None
        assert request.request_id == request.state.pending.request_id
        assert request.response.type.value == name

    end_examples = paths["/api/v1/wizard/interview/end"]["post"]["requestBody"][
        "content"
    ]["application/json"]["examples"]
    assert set(end_examples) == {"finish_latest_state"}
    InterviewEndRequest.model_validate(end_examples["finish_latest_state"]["value"])


def test_lifecycle_response_examples_cover_success_and_safe_retry(
    document: dict[str, Any],
) -> None:
    paths = document["paths"]

    started = paths["/api/v1/wizard/interview/start"]["post"]["responses"]["200"][
        "content"
    ]["application/json"]["examples"]["awaiting_response"]["value"]
    InterviewSuccess.model_validate(started)

    retry = paths["/api/v1/wizard/interview/turn"]["post"]["responses"]["503"][
        "content"
    ]["application/json"]["examples"]["retry_latest_state"]["value"]
    failure = InterviewFailure.model_validate(retry)
    assert failure.retryable is True
    assert failure.state is not None


def test_concrete_request_models_have_flat_required_fields(
    document: dict[str, Any],
) -> None:
    schemas = document["components"]["schemas"]

    start = schemas["InterviewStartRequest"]
    assert start["required"] == ["description"]
    assert start["additionalProperties"] is False
    assert "documents" in start["properties"]
    assert "documents" not in start["required"]

    turn = schemas["InterviewTurnRequest"]
    assert set(turn["required"]) == {"state", "request_id", "response"}
    assert turn["additionalProperties"] is False

    end = schemas["InterviewEndRequest"]
    assert end["required"] == ["state"]
    assert end["additionalProperties"] is False


def test_response_union_is_discriminated_by_result_type(
    document: dict[str, Any],
) -> None:
    paths = document["paths"]
    result = paths["/api/v1/wizard/interview/turn"]["post"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    assert result["discriminator"]["propertyName"] == "type"
    assert set(result["discriminator"]["mapping"]) == {"success", "failure"}


def test_turn_response_body_is_discriminated_by_typed_response_kind(
    document: dict[str, Any],
) -> None:
    schemas = document["components"]["schemas"]
    response = schemas["InterviewTurnRequest"]["properties"]["response"]

    assert response["discriminator"]["propertyName"] == "type"
    assert set(response["discriminator"]["mapping"]) == {
        "chat",
        "choice",
        "form",
    }


def test_state_schema_bounds_history_and_requires_non_null_pending_metadata(
    document: dict[str, Any],
) -> None:
    schemas = document["components"]["schemas"]

    assert schemas["InterviewState-Input"]["properties"]["history"]["maxItems"] == 12
    for name in ("ChatRequest", "ChoiceRequest", "FormRequest"):
        request = schemas[f"{name}-Input" if name == "ChoiceRequest" else name]
        assert {"request_id", "stage"} <= set(request["required"])
        assert request["properties"]["request_id"] == {"type": "string"}
        assert request["properties"]["stage"] == {
            "$ref": "#/components/schemas/InterviewStep"
        }


def test_the_engine_status_has_queued_and_its_place(document: dict[str, Any]) -> None:
    schema = document["components"]["schemas"]["EngineStatus"]

    assert "queued" in schema["properties"]["status"]["enum"]
    assert "queue_ahead" in schema["required"]
    assert {"type": "integer"} in schema["properties"]["queue_ahead"]["anyOf"]


def test_only_the_engine_start_routes_document_503(document: dict[str, Any]) -> None:
    # 503 is engine_stopping, for a start while the server shuts down. A busy engine
    # queues the start, so no route gives 503 for that.
    paths = document["paths"]

    engine = {
        (path, method): operation
        for path, operations in paths.items()
        if path.startswith("/api/v1/engine/")
        for method, operation in operations.items()
    }

    assert sorted(
        path for (path, _), op in engine.items() if "503" in op["responses"]
    ) == [
        "/api/v1/engine/evaluate/{experiment_id}",
        "/api/v1/engine/evaluate/{experiment_id}/resume",
        "/api/v1/engine/simulate",
        "/api/v1/engine/simulate/{experiment_id}/resume",
    ]
