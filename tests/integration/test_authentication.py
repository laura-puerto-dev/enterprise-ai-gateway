"""Integration tests for gateway authentication."""

import httpx
import pytest

pytestmark = pytest.mark.integration


def test_request_without_credentials_is_rejected(
    gateway_client: httpx.Client,
) -> None:
    """Verify that unauthenticated requests are rejected."""
    response = gateway_client.get("/v1/models")

    assert response.status_code == 401


def test_request_with_invalid_credentials_is_rejected(
    gateway_client: httpx.Client,
) -> None:
    """Verify that requests with invalid API keys are rejected."""
    response = gateway_client.get(
        "/v1/models",
        headers={"Authorization": "Bearer sk-invalid-test-key"},
    )

    assert response.status_code == 401


def test_request_with_valid_master_key_is_accepted(
    gateway_client: httpx.Client,
    gateway_master_key: str,
) -> None:
    """Verify that the master key grants access to the model catalog."""
    response = gateway_client.get(
        "/v1/models",
        headers={"Authorization": f"Bearer {gateway_master_key}"},
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["object"] == "list"
    assert isinstance(payload["data"], list)
