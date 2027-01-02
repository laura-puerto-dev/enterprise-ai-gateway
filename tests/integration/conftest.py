"""Shared fixtures for gateway integration tests."""

import json
import os
import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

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


@pytest.fixture(scope="session")
def docker_cli() -> str:
    """Locate the Docker CLI executable."""
    executable = shutil.which("docker")

    if executable is None:
        pytest.fail("Docker CLI is required for runtime security tests.", pytrace=False)

    return executable


@pytest.fixture(scope="session")
def run_docker(docker_cli: str) -> Callable[..., str]:
    """Provide a controlled Docker CLI command runner."""

    def run(*args: str) -> str:
        # Arguments are supplied by trusted integration test code.
        result = subprocess.run(  # noqa: S603
            [docker_cli, *args],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )

        if result.returncode != 0:
            pytest.fail(
                f"Docker command failed with exit code {result.returncode}.",
                pytrace=False,
            )

        return result.stdout.strip()

    return run


@pytest.fixture(scope="session")
def container_id(run_docker: Callable[..., str]) -> Callable[[str], str]:
    """Resolve the running container ID for a Compose service."""

    def resolve(service: str) -> str:
        container_ids = run_docker("compose", "ps", "-q", service).splitlines()

        if len(container_ids) != 1:
            pytest.fail(
                f"Expected exactly one running container for service '{service}'.",
                pytrace=False,
            )

        return container_ids[0]

    return resolve


@pytest.fixture(scope="session")
def inspect_container(
    run_docker: Callable[..., str],
    container_id: Callable[[str], str],
) -> Callable[[str, str], Any]:
    """Inspect a selected container field and deserialize its JSON value."""

    def inspect(service: str, field: str) -> Any:
        output = run_docker(
            "inspect",
            "--type",
            "container",
            "--format",
            "{{json ." + field + "}}",
            container_id(service),
        )

        return json.loads(output)

    return inspect


@pytest.fixture(scope="session")
def inspect_network(
    run_docker: Callable[..., str],
) -> Callable[[str, str], Any]:
    """Inspect a selected Docker network field."""

    def inspect(network: str, field: str) -> Any:
        output = run_docker(
            "network",
            "inspect",
            "--format",
            "{{json ." + field + "}}",
            network,
        )

        return json.loads(output)

    return inspect
