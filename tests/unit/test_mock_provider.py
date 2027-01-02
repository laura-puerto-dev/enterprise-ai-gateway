import secrets
import time
from dataclasses import FrozenInstanceError
from types import MappingProxyType
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI

from mocks.llm_provider.main import create_app
from mocks.llm_provider.models import MODEL_CATALOG

pytestmark = pytest.mark.unit


def test_application_requires_configured_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject application initialization without a credential."""
    monkeypatch.delenv("MOCK_PROVIDER_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="MOCK_PROVIDER_API_KEY"):
        create_app()


@pytest.mark.parametrize(
    "invalid_key",
    [
        "",
        "   ",
        "invalid key",
        "invalid\nkey",
        "\u00f1",
        "invalid\x00key",
    ],
    ids=[
        "empty",
        "whitespace",
        "embedded-space",
        "newline",
        "non-ascii",
        "control-character",
    ],
)
def test_application_rejects_invalid_api_key(
    invalid_key: str,
) -> None:
    """Reject invalid provider credential configurations."""
    with pytest.raises(RuntimeError, match="MOCK_PROVIDER_API_KEY"):
        create_app(api_key=invalid_key)


@pytest.mark.anyio
async def test_application_accepts_environment_api_key(
    monkeypatch: pytest.MonkeyPatch,
    mock_api_key: str,
) -> None:
    """Authenticate using a credential supplied through the environment."""
    monkeypatch.setenv("MOCK_PROVIDER_API_KEY", mock_api_key)

    app = create_app()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        follow_redirects=False,
        trust_env=False,
    ) as client:
        response = await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {mock_api_key}"},
            json={
                "model": "mock-small",
                "messages": [{"role": "user", "content": "Hello"}],
            },
        )

    assert response.status_code == 200


@pytest.mark.anyio
async def test_explicit_api_key_takes_precedence(
    monkeypatch: pytest.MonkeyPatch,
    mock_api_key: str,
) -> None:
    """Prefer the explicitly supplied credential over the environment."""
    environment_key = secrets.token_hex(32)
    monkeypatch.setenv("MOCK_PROVIDER_API_KEY", environment_key)

    app = create_app(api_key=mock_api_key)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        follow_redirects=False,
        trust_env=False,
    ) as client:
        payload = {
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
        }

        accepted = await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {mock_api_key}"},
            json=payload,
        )

        rejected = await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {environment_key}"},
            json=payload,
        )

    assert accepted.status_code == 200
    assert rejected.status_code == 401


def test_application_disables_debug_mode(
    mock_app: FastAPI,
) -> None:
    """Ensure debug mode is disabled."""
    assert mock_app.debug is False


@pytest.mark.anyio
@pytest.mark.parametrize(
    "path",
    ["/docs", "/redoc", "/openapi.json"],
)
async def test_application_disables_api_documentation(
    mock_client: httpx.AsyncClient,
    path: str,
) -> None:
    """Ensure interactive documentation and schema routes are unavailable."""
    response = await mock_client.get(path)

    assert response.status_code == 404


@pytest.mark.anyio
async def test_health_endpoint_requires_no_authentication(
    mock_client: httpx.AsyncClient,
) -> None:
    """Verify that the health endpoint requires no credentials."""
    response = await mock_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


@pytest.mark.anyio
@pytest.mark.parametrize("scheme", ["Bearer", "bearer"])
async def test_valid_provider_credentials_are_accepted(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
    scheme: str,
) -> None:
    """Accept valid credentials with a case-insensitive Bearer scheme."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"{scheme} {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )

    assert response.status_code == 200


@pytest.mark.anyio
@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "Bearer invalid-credential",
        "Basic invalid-credential",
        "Bearer invalid-credential extra",
    ],
    ids=[
        "missing",
        "empty",
        "missing-separator",
        "missing-token",
        "invalid-token",
        "invalid-scheme",
        "extra-token",
    ],
)
async def test_invalid_provider_credentials_are_rejected(
    mock_client: httpx.AsyncClient,
    authorization: str | None,
) -> None:
    """Reject invalid credentials with a consistent sanitized error."""
    headers = {"Authorization": authorization} if authorization is not None else {}

    response = await mock_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {
        "error": {
            "message": "Invalid API key.",
            "type": "authentication_error",
            "param": None,
            "code": "invalid_api_key",
        }
    }


@pytest.mark.anyio
async def test_authentication_precedes_payload_validation(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Authenticate callers before parsing malformed JSON payloads."""
    malformed_json = '{"model":'

    unauthorized = await mock_client.post(
        "/v1/chat/completions",
        content=malformed_json,
        headers={"Content-Type": "application/json"},
    )

    authenticated = await mock_client.post(
        "/v1/chat/completions",
        content=malformed_json,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {mock_api_key}",
        },
    )

    assert unauthorized.status_code == 401
    assert unauthorized.json()["error"]["code"] == "invalid_api_key"

    assert authenticated.status_code == 400
    assert authenticated.json()["error"]["code"] == "invalid_request"


@pytest.mark.anyio
async def test_validation_errors_do_not_expose_request_content(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Ensure invalid payloads do not expose submitted content."""
    sensitive_content = secrets.token_hex(32)

    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [
                {
                    "role": "user",
                    "content": {"value": sensitive_content},
                }
            ],
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": "Invalid request payload.",
            "type": "invalid_request_error",
            "param": None,
            "code": "invalid_request",
        }
    }
    assert sensitive_content not in response.text
    assert mock_api_key not in response.text


def test_model_catalog_contains_expected_models() -> None:
    """Ensure the catalog contains exactly the supported mock models."""
    assert set(MODEL_CATALOG) == {
        "mock-small",
        "mock-medium",
        "mock-large",
    }


@pytest.mark.parametrize(
    ("model_name", "prompt_tokens", "completion_tokens", "total_tokens"),
    [
        ("mock-small", 100, 50, 150),
        ("mock-medium", 200, 100, 300),
        ("mock-large", 400, 200, 600),
    ],
)
def test_model_catalog_defines_expected_token_usage(
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
) -> None:
    """Verify the synthetic token usage defined for each model."""
    model = MODEL_CATALOG[model_name]

    assert model.prompt_tokens == prompt_tokens
    assert model.completion_tokens == completion_tokens
    assert model.total_tokens == total_tokens
    assert model.total_tokens == model.prompt_tokens + model.completion_tokens


def test_model_catalog_is_immutable() -> None:
    """Ensure the model catalog uses an immutable mapping."""
    assert isinstance(MODEL_CATALOG, MappingProxyType)


def test_model_configuration_is_immutable() -> None:
    """Ensure model configurations reject attribute modifications."""
    model = MODEL_CATALOG["mock-small"]

    with pytest.raises(FrozenInstanceError):
        setattr(model, "prompt_tokens", 999)  # noqa: B010


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("model_name", "prompt_tokens", "completion_tokens", "total_tokens"),
    [
        ("mock-small", 100, 50, 150),
        ("mock-medium", 200, 100, 300),
        ("mock-large", 400, 200, 600),
    ],
)
async def test_chat_completion_returns_expected_response(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
) -> None:
    """Verify the response contract and synthetic usage for each model."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": model_name,
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )

    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/json"

    payload = response.json()

    assert set(payload) == {
        "id",
        "object",
        "created",
        "model",
        "choices",
        "usage",
    }
    assert payload["object"] == "chat.completion"
    assert payload["model"] == model_name
    assert payload["choices"] == [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": f"This is a simulated response from {model_name}.",
            },
            "finish_reason": "stop",
        }
    ]
    assert payload["usage"] == {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
    }


@pytest.mark.anyio
async def test_completion_content_and_usage_are_deterministic(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Ensure different prompts produce identical simulated content and usage."""
    first = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-medium",
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )

    second = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-medium",
            "messages": [
                {"role": "system", "content": "You are a technical assistant."},
                {"role": "user", "content": "Explain database transactions."},
            ],
        },
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["choices"] == second.json()["choices"]
    assert first.json()["usage"] == second.json()["usage"]


@pytest.mark.anyio
async def test_completion_identifiers_are_unique(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Generate a distinct UUID-based identifier for each completion."""
    identifiers: set[str] = set()

    for _ in range(5):
        response = await mock_client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {mock_api_key}"},
            json={
                "model": "mock-small",
                "messages": [{"role": "user", "content": "Hello"}],
            },
        )

        assert response.status_code == 200

        completion_id = response.json()["id"]

        assert completion_id.startswith("chatcmpl-mock-")

        uuid_value = UUID(completion_id.removeprefix("chatcmpl-mock-"))

        assert uuid_value.version == 4

        identifiers.add(completion_id)

    assert len(identifiers) == 5


@pytest.mark.anyio
async def test_completion_timestamp_represents_current_time(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Ensure the completion timestamp is a valid current Unix timestamp."""
    before = int(time.time())

    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )

    after = int(time.time())

    assert response.status_code == 200

    created = response.json()["created"]

    assert type(created) is int
    assert before <= created <= after


@pytest.mark.anyio
async def test_optional_generation_parameters_preserve_simulated_response(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Accept supported optional parameters without changing synthetic usage."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "temperature": 0.7,
            "top_p": 0.9,
            "stream": False,
            "n": 1,
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["choices"][0]["message"]["content"] == (
        "This is a simulated response from mock-small."
    )
    assert payload["usage"] == {
        "prompt_tokens": 100,
        "completion_tokens": 50,
        "total_tokens": 150,
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "max_tokens",
    [50, 100],
    ids=["exact-limit", "above-limit"],
)
async def test_completion_accepts_sufficient_token_limit(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
    max_tokens: int,
) -> None:
    """Accept token limits that accommodate the synthetic completion."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "max_tokens": max_tokens,
        },
    )

    assert response.status_code == 200
    assert response.json()["usage"]["completion_tokens"] == 50


@pytest.mark.anyio
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"messages": [{"role": "user", "content": "Hello"}]},
        {"model": "mock-small"},
        {
            "model": "",
            "messages": [{"role": "user", "content": "Hello"}],
        },
        {"model": "mock-small", "messages": []},
        {
            "model": "mock-small",
            "messages": [{"role": "invalid", "content": "Hello"}],
        },
        {
            "model": "mock-small",
            "messages": [{"role": "user", "content": 123}],
        },
        {
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "temperature": -0.1,
        },
        {
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "temperature": 2.1,
        },
        {
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "max_tokens": 0,
        },
        {
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "max_tokens": "100",
        },
        {
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": "false",
        },
    ],
    ids=[
        "empty-payload",
        "missing-model",
        "missing-messages",
        "empty-model",
        "empty-messages",
        "invalid-role",
        "invalid-content-type",
        "temperature-below-minimum",
        "temperature-above-maximum",
        "zero-max-tokens",
        "string-max-tokens",
        "string-stream",
    ],
)
async def test_invalid_request_payload_is_rejected(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
    payload: dict[str, object],
) -> None:
    """Reject invalid request fields with a consistent error response."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json=payload,
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": "Invalid request payload.",
            "type": "invalid_request_error",
            "param": None,
            "code": "invalid_request",
        }
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"[]",
        b"\xff",
    ],
    ids=[
        "empty-body",
        "json-array",
        "invalid-encoding",
    ],
)
async def test_invalid_request_body_is_rejected(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
    content: bytes,
) -> None:
    """Reject invalid request bodies without exposing parsing details."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {mock_api_key}",
        },
        content=content,
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": "Invalid request payload.",
            "type": "invalid_request_error",
            "param": None,
            "code": "invalid_request",
        }
    }


@pytest.mark.anyio
async def test_unknown_model_is_rejected(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Return a model-not-found error for unsupported model identifiers."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-unknown",
            "messages": [{"role": "user", "content": "Hello"}],
        },
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "message": "The requested model does not exist.",
            "type": "invalid_request_error",
            "param": "model",
            "code": "model_not_found",
        }
    }


@pytest.mark.anyio
async def test_streaming_request_is_rejected(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Reject streaming requests until streaming support is implemented."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": True,
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": "Streaming is not supported.",
            "type": "invalid_request_error",
            "param": "stream",
            "code": "streaming_not_supported",
        }
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        (
            "tools",
            [
                {
                    "type": "function",
                    "function": {"name": "get_status"},
                }
            ],
        ),
        ("tool_choice", "auto"),
        ("response_format", {"type": "json_object"}),
        ("max_completion_tokens", 100),
    ],
    ids=[
        "tools",
        "tool-choice",
        "response-format",
        "max-completion-tokens",
    ],
)
async def test_unsupported_generation_parameter_is_rejected(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
    parameter: str,
    value: object,
) -> None:
    """Reject generation parameters that the provider cannot simulate."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            parameter: value,
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": f"Parameter '{parameter}' is not supported.",
            "type": "invalid_request_error",
            "param": parameter,
            "code": "unsupported_parameter",
        }
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "n",
    [0, 2, True, 1.0],
    ids=[
        "zero-completions",
        "multiple-completions",
        "boolean-value",
        "float-value",
    ],
)
async def test_unsupported_completion_count_is_rejected(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
    n: int | bool | float,
) -> None:
    """Reject completion counts other than the integer value one."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "n": n,
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": "Only one completion per request is supported.",
            "type": "invalid_request_error",
            "param": "n",
            "code": "unsupported_parameter",
        }
    }


@pytest.mark.anyio
async def test_completion_rejects_insufficient_token_limit(
    mock_client: httpx.AsyncClient,
    mock_api_key: str,
) -> None:
    """Reject a token limit below the synthetic completion size."""
    response = await mock_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {mock_api_key}"},
        json={
            "model": "mock-small",
            "messages": [{"role": "user", "content": "Hello"}],
            "max_tokens": 49,
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "message": "The token limit is below the synthetic completion size.",
            "type": "invalid_request_error",
            "param": "max_tokens",
            "code": "max_tokens_too_low",
        }
    }
