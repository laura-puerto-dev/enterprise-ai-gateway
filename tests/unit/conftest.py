"""Shared fixtures for isolated mock provider tests."""

import secrets
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from mocks.llm_provider.main import create_app


@pytest.fixture
def anyio_backend() -> str:
    """Run asynchronous tests using the asyncio backend."""
    return "asyncio"


@pytest.fixture
def mock_api_key() -> str:
    """Generate an independent credential for each test."""
    return secrets.token_hex(32)


@pytest.fixture
def mock_app(mock_api_key: str) -> FastAPI:
    """Create an isolated mock provider application."""
    return create_app(api_key=mock_api_key)


@pytest.fixture
async def mock_client(
    mock_app: FastAPI,
    anyio_backend: str,
) -> AsyncIterator[httpx.AsyncClient]:
    """Provide an in-process HTTP client for the mock provider."""
    transport = httpx.ASGITransport(app=mock_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
        follow_redirects=False,
        trust_env=False,
    ) as client:
        yield client
