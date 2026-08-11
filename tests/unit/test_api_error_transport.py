from __future__ import annotations

import asyncio
import json

from fastapi import HTTPException, Request

from uv_fleet.api.errors import http_exception_handler


def _request() -> Request:
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/test",
            "raw_path": b"/test",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 1),
            "server": ("127.0.0.1", 8000),
            "state": {"request_id": "request-test"},
        }
    )


def test_http_exception_handler_preserves_structured_error_payload() -> None:
    response = asyncio.run(
        http_exception_handler(
            _request(),
            HTTPException(
                status_code=409,
                detail={"code": "STATE_CONFLICT", "message": "changed", "retryable": True},
            ),
        )
    )
    payload = json.loads(response.body)
    assert payload["code"] == "STATE_CONFLICT"
    assert payload["request_id"] == "request-test"


def test_http_exception_handler_normalizes_unstructured_error_payload() -> None:
    response = asyncio.run(
        http_exception_handler(_request(), HTTPException(status_code=503, detail="temporarily unavailable"))
    )
    payload = json.loads(response.body)
    assert payload["code"] == "SERVICE_UNAVAILABLE"
    assert payload["retryable"] is True
    assert payload["request_id"] == "request-test"


def test_domain_error_transport_maps_semantic_error_kind() -> None:
    from uv_fleet.api.errors import domain_exception_handler
    from uv_fleet.core.errors import ExecutionBusy, InvalidRequest, JournalCorruption, RunNotFound

    cases = (
        (InvalidRequest("bad input"), 400),
        (RunNotFound("missing"), 404),
        (ExecutionBusy("busy"), 409),
        (JournalCorruption("corrupt"), 500),
    )
    for error, expected_status in cases:
        response = asyncio.run(domain_exception_handler(_request(), error))
        payload = json.loads(response.body)
        assert response.status_code == expected_status
        assert payload["code"] == error.code
        assert payload["request_id"] == "request-test"
