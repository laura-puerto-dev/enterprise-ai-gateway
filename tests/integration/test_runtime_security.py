"""Integration tests for container runtime security controls."""

from collections.abc import Callable
from typing import Any

import pytest

pytestmark = pytest.mark.integration

BACKEND_NETWORK = "enterprise-ai-gateway_backend"
FRONTEND_NETWORK = "enterprise-ai-gateway_frontend"


@pytest.mark.parametrize("service", ["gateway", "postgres"])
def test_container_is_not_privileged(
    inspect_container: Callable[[str, str], Any],
    service: str,
) -> None:
    """Verify that privileged mode is disabled."""
    assert inspect_container(service, "HostConfig.Privileged") is False


@pytest.mark.parametrize("service", ["gateway", "postgres"])
def test_container_prevents_privilege_escalation(
    inspect_container: Callable[[str, str], Any],
    service: str,
) -> None:
    """Verify that the no-new-privileges security option is configured."""
    security_options = inspect_container(service, "HostConfig.SecurityOpt") or []

    assert "no-new-privileges:true" in security_options


def test_gateway_drops_all_capabilities(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that all Linux capabilities are dropped."""
    capabilities = inspect_container("gateway", "HostConfig.CapDrop") or []

    assert "ALL" in capabilities


def test_gateway_has_no_added_capabilities(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that no additional Linux capabilities are granted."""
    assert not inspect_container("gateway", "HostConfig.CapAdd")


def test_gateway_root_filesystem_is_read_only(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that the gateway root filesystem is read-only."""
    assert inspect_container("gateway", "HostConfig.ReadonlyRootfs") is True


def test_gateway_has_only_expected_mounts(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that only approved filesystem mounts are present."""
    mounts = inspect_container("gateway", "Mounts")

    assert len(mounts) == 1

    mount = mounts[0]

    assert mount["Type"] == "bind"
    assert mount["Destination"] == "/app/config.yaml"
    assert mount["RW"] is False


def test_postgres_has_only_expected_mounts(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that PostgreSQL only mounts its persistent data volume."""
    mounts = inspect_container("postgres", "Mounts")

    assert len(mounts) == 1

    mount = mounts[0]

    assert mount["Type"] == "volume"
    assert mount["Destination"] == "/var/lib/postgresql/data"
    assert mount["RW"] is True


@pytest.mark.parametrize("service", ["gateway", "postgres"])
def test_main_process_runs_without_root(
    run_docker: Callable[..., str],
    service: str,
) -> None:
    """Verify that the main process runs with non-root user IDs."""
    status = run_docker("compose", "exec", "-T", service, "cat", "/proc/1/status")

    uid_line = next(line for line in status.splitlines() if line.startswith("Uid:"))
    user_ids = [int(value) for value in uid_line.split()[1:]]

    assert len(user_ids) == 4
    assert all(uid > 0 for uid in user_ids)


@pytest.mark.parametrize("service", ["gateway", "postgres"])
def test_main_process_cannot_gain_new_privileges(
    run_docker: Callable[..., str],
    service: str,
) -> None:
    """Verify that no-new-privileges is enforced on the main process."""
    status = run_docker("compose", "exec", "-T", service, "cat", "/proc/1/status")

    privileges_line = next(
        line for line in status.splitlines() if line.startswith("NoNewPrivs:")
    )

    assert privileges_line.split()[1] == "1"


def test_gateway_main_process_has_no_effective_capabilities(
    run_docker: Callable[..., str],
) -> None:
    """Verify that the gateway main process has no effective capabilities."""
    status = run_docker("compose", "exec", "-T", "gateway", "cat", "/proc/1/status")

    capabilities_line = next(
        line for line in status.splitlines() if line.startswith("CapEff:")
    )

    assert int(capabilities_line.split()[1], 16) == 0


def test_gateway_is_published_only_on_localhost(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that the gateway is only published on the local interface."""
    port_bindings = inspect_container("gateway", "HostConfig.PortBindings")

    assert port_bindings == {
        "4000/tcp": [
            {
                "HostIp": "127.0.0.1",
                "HostPort": "4000",
            }
        ]
    }


def test_postgres_has_no_published_ports(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that PostgreSQL has no ports published to the host."""
    assert not inspect_container("postgres", "HostConfig.PortBindings")


def test_gateway_is_connected_to_expected_networks(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that the gateway belongs only to the approved networks."""
    networks = inspect_container("gateway", "NetworkSettings.Networks")

    assert set(networks) == {BACKEND_NETWORK, FRONTEND_NETWORK}


def test_postgres_is_connected_only_to_backend(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that PostgreSQL is isolated within the backend network."""
    networks = inspect_container("postgres", "NetworkSettings.Networks")

    assert set(networks) == {BACKEND_NETWORK}


def test_backend_network_is_internal(
    inspect_network: Callable[[str, str], Any],
) -> None:
    """Verify that the backend uses an internal bridge network."""
    assert inspect_network(BACKEND_NETWORK, "Driver") == "bridge"
    assert inspect_network(BACKEND_NETWORK, "Internal") is True


def test_frontend_network_allows_external_connectivity(
    inspect_network: Callable[[str, str], Any],
) -> None:
    """Verify that the frontend uses a non-internal bridge network."""
    assert inspect_network(FRONTEND_NETWORK, "Driver") == "bridge"
    assert inspect_network(FRONTEND_NETWORK, "Internal") is False


@pytest.mark.parametrize(
    ("service", "expected_cpus"),
    [
        ("gateway", 2),
        ("postgres", 1),
    ],
)
def test_container_has_expected_cpu_limit(
    inspect_container: Callable[[str, str], Any],
    service: str,
    expected_cpus: int,
) -> None:
    """Verify that the container has the expected CPU limit."""
    nano_cpus = inspect_container(service, "HostConfig.NanoCpus")

    assert nano_cpus == expected_cpus * 10**9


@pytest.mark.parametrize(
    ("service", "expected_memory_gib"),
    [
        ("gateway", 2),
        ("postgres", 1),
    ],
)
def test_container_has_expected_memory_limit(
    inspect_container: Callable[[str, str], Any],
    service: str,
    expected_memory_gib: int,
) -> None:
    """Verify that the container has the expected memory limit."""
    memory = inspect_container(service, "HostConfig.Memory")

    assert memory == expected_memory_gib * 1024**3


@pytest.mark.parametrize("service", ["gateway", "postgres"])
def test_container_has_no_additional_swap_allowance(
    inspect_container: Callable[[str, str], Any],
    service: str,
) -> None:
    """Verify that the container has no additional swap allowance."""
    memory = inspect_container(service, "HostConfig.Memory")
    memory_swap = inspect_container(service, "HostConfig.MemorySwap")

    assert memory > 0
    assert memory_swap == memory


def test_gateway_has_expected_pid_limit(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that the gateway has a bounded process count."""
    assert inspect_container("gateway", "HostConfig.PidsLimit") == 256


def test_postgres_has_expected_shared_memory_size(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that PostgreSQL has the expected shared memory size."""
    assert inspect_container("postgres", "HostConfig.ShmSize") == 128 * 1024**2


def test_gateway_has_only_expected_tmpfs_mounts(
    inspect_container: Callable[[str, str], Any],
) -> None:
    """Verify that writable temporary filesystems are explicitly restricted."""
    tmpfs = inspect_container("gateway", "HostConfig.Tmpfs")

    assert tmpfs == {
        "/app/.cache": "rw,nosuid,nodev,size=64m,uid=65532,gid=65532,mode=0700",
        "/tmp": "rw,nosuid,nodev,size=64m,mode=1777",  # noqa: S108
    }
