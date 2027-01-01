"""Shared fixtures for gateway integration tests."""

import os
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def gateway_base_url() -> str:
    """Return the local gateway URL configured for integration tests."""
    return "http://127.0.0.1:4000"


@pytest.fixture(scope="session")
def gateway_master_key() -> str:
    """Return the configured gateway master key."""
    local_config = dotenv_values(PROJECT_ROOT / ".env")

    master_key = os.getenv(
        "LITELLM_MASTER_KEY",
        local_config.get("LITELLM_MASTER_KEY"),
    )

    if not master_key:
        pytest.fail(
            "LITELLM_MASTER_KEY is required for authenticated integration tests.",
            pytrace=False,
        )

    return master_key


@pytest.fixture(scope="session")
def gateway_client(gateway_base_url: str) -> Iterator[httpx.Client]:
    """Provide an HTTP client without default authentication credentials."""
    with httpx.Client(
        base_url=gateway_base_url,
        timeout=10.0,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        yield client
