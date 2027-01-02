"""FastAPI application for the simulated LLM provider."""

import os
import secrets
import time
from json import JSONDecodeError
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from mocks.llm_provider.models import MODEL_CATALOG
from mocks.llm_provider.schemas import (
    AssistantMessage,
    ChatCompletionChoice,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ErrorDetail,
    ErrorResponse,
    TokenUsage,
)


class ProviderError(Exception):
    """Represent an expected error returned by the simulated provider."""

    def __init__(
        self,
        *,
        status_code: int,
        message: str,
        error_type: str,
        code: str,
        param: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = ErrorDetail(
            message=message,
            type=error_type,
            param=param,
            code=code,
        )


def resolve_api_key(api_key: str | None = None) -> str:
    """Resolve and validate the provider authentication credential."""
    resolved_key = (
        api_key if api_key is not None else os.getenv("MOCK_PROVIDER_API_KEY")
    )

    if (
        not resolved_key
        or not resolved_key.isascii()
        or not resolved_key.isprintable()
        or any(character.isspace() for character in resolved_key)
    ):
        raise RuntimeError(
            "MOCK_PROVIDER_API_KEY must be a non-empty ASCII token without whitespace."
        )

    return resolved_key


def authenticate_request(
    authorization: str | None,
    expected_api_key: str,
) -> None:
    """Validate the Bearer credential supplied by the caller."""
    scheme, _, credentials = (authorization or "").partition(" ")

    if (
        scheme.lower() == "bearer"
        and credentials.isascii()
        and secrets.compare_digest(credentials, expected_api_key)
    ):
        return

    raise ProviderError(
        status_code=status.HTTP_401_UNAUTHORIZED,
        message="Invalid API key.",
        error_type="authentication_error",
        code="invalid_api_key",
    )


async def provider_error_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    """Serialize an expected provider error without exposing secrets."""
    if not isinstance(exc, ProviderError):
        raise exc

    headers = (
        {"WWW-Authenticate": "Bearer"}
        if exc.status_code == status.HTTP_401_UNAUTHORIZED
        else None
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(error=exc.detail).model_dump(mode="json"),
        headers=headers,
    )


async def validation_error_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    """Return a sanitized error for invalid request payloads."""
    if not isinstance(exc, RequestValidationError):
        raise exc

    error = ErrorDetail(
        message="Invalid request payload.",
        type="invalid_request_error",
        code="invalid_request",
    )

    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=ErrorResponse(error=error).model_dump(mode="json"),
    )


async def parse_completion_request(
    request: Request,
) -> ChatCompletionRequest:
    """Parse and validate the supported chat completion request."""
    try:
        payload = await request.json()
        completion_request = ChatCompletionRequest.model_validate(payload)
    except (JSONDecodeError, UnicodeDecodeError, ValidationError):
        raise ProviderError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Invalid request payload.",
            error_type="invalid_request_error",
            code="invalid_request",
        ) from None

    for parameter in (
        "tools",
        "tool_choice",
        "response_format",
        "max_completion_tokens",
    ):
        if payload.get(parameter) is not None:
            raise ProviderError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"Parameter '{parameter}' is not supported.",
                error_type="invalid_request_error",
                code="unsupported_parameter",
                param=parameter,
            )

    if payload.get("n") is not None and (
        type(payload["n"]) is not int or payload["n"] != 1
    ):
        raise ProviderError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Only one completion per request is supported.",
            error_type="invalid_request_error",
            code="unsupported_parameter",
            param="n",
        )

    return completion_request


def generate_completion(
    request: ChatCompletionRequest,
) -> ChatCompletionResponse:
    """Generate a deterministic completion with synthetic token usage."""
    model = MODEL_CATALOG.get(request.model)

    if model is None:
        raise ProviderError(
            status_code=status.HTTP_404_NOT_FOUND,
            message="The requested model does not exist.",
            error_type="invalid_request_error",
            code="model_not_found",
            param="model",
        )

    if request.stream:
        raise ProviderError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Streaming is not supported.",
            error_type="invalid_request_error",
            code="streaming_not_supported",
            param="stream",
        )

    if request.max_tokens is not None and request.max_tokens < model.completion_tokens:
        raise ProviderError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="The token limit is below the synthetic completion size.",
            error_type="invalid_request_error",
            code="max_tokens_too_low",
            param="max_tokens",
        )

    return ChatCompletionResponse(
        id=f"chatcmpl-mock-{uuid4().hex}",
        created=int(time.time()),
        model=request.model,
        choices=[
            ChatCompletionChoice(
                message=AssistantMessage(
                    content=f"This is a simulated response from {request.model}."
                ),
            )
        ],
        usage=TokenUsage(
            prompt_tokens=model.prompt_tokens,
            completion_tokens=model.completion_tokens,
            total_tokens=model.total_tokens,
        ),
    )


def create_app(api_key: str | None = None) -> FastAPI:
    """Create the simulated provider with an independent API credential."""
    expected_api_key = resolve_api_key(api_key)

    app = FastAPI(
        title="Simulated LLM Provider",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        debug=False,
    )

    app.add_exception_handler(ProviderError, provider_error_handler)
    app.add_exception_handler(
        RequestValidationError,
        validation_error_handler,
    )

    async def authenticated_completion_request(
        request: Request,
    ) -> ChatCompletionRequest:
        """Authenticate the caller before parsing the request payload."""
        authenticate_request(
            request.headers.get("authorization"),
            expected_api_key,
        )
        return await parse_completion_request(request)

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Report provider availability."""
        return {"status": "healthy"}

    @app.post("/v1/chat/completions")
    async def chat_completions(
        request: Annotated[
            ChatCompletionRequest,
            Depends(authenticated_completion_request),
        ],
    ) -> ChatCompletionResponse:
        """Return a simulated chat completion."""
        return generate_completion(request)

    return app
