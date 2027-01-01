"""Integration tests for gateway health endpoints."""

import httpx
import pytest

pytestmark = pytest.mark.integration


def test_gateway_liveness(gateway_client: httpx.Client) -> None:
    """Verify that the gateway process is alive and responsive."""
    response = gateway_client.get("/health/liveliness")

    assert response.status_code == 200


def test_gateway_readiness(gateway_client: httpx.Client) -> None:
    """Verify that the gateway reports itself as ready."""
    response = gateway_client.get("/health/readiness")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_gateway_database_connectivity(gateway_client: httpx.Client) -> None:
    """Verify that the gateway reports an active database connection."""
    response = gateway_client.get("/health/readiness")

    assert response.status_code == 200
    assert response.json()["db"] == "connected"
