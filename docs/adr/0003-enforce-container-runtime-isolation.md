# ADR 0003: Enforce Container Runtime Isolation

- **Status:** Accepted
- **Date:** 2027-01-02

## Context

The Enterprise AI Gateway runs third-party software that processes requests, manages credentials, and maintains persistent application state.

Container image verification reduces supply chain risks but does not eliminate the risks associated with executing third-party software. A compromised application, vulnerable dependency, or infrastructure misconfiguration could expose sensitive information, access host resources, or affect service availability.

The platform therefore requires runtime security controls that complement the image verification policy established in ADR 0002.

The initial deployment targets a local development environment using Docker Compose. Security controls must be proportionate to this environment while establishing a foundation for future production deployments.

## Decision

Apply a defense-in-depth strategy based on least privilege, network segmentation, restricted filesystem access, and bounded resource consumption.

Security controls will be tailored to the operational requirements of each service rather than applied indiscriminately.

### Network Segmentation

Define two Docker bridge networks:

- `frontend`: a non-internal network supporting host connectivity and future external LLM provider integrations.
- `backend`: an internal network for communication between the gateway and supporting services.

The gateway is connected to both networks. PostgreSQL is connected exclusively to the backend network.

The gateway publishes its HTTP endpoint on `127.0.0.1:4000`. PostgreSQL does not publish any ports to the host.

An initial single-network design using only the internal backend network prevented host connectivity in the tested Docker Desktop environment. The dual-network design resolves this limitation while preserving PostgreSQL network isolation.

The gateway is intentionally permitted outbound connectivity. This is a functional requirement for future external provider integrations, not an unrestricted production egress policy.

Future simulated LLM providers will be connected exclusively to the backend network.

### Process Isolation and Least Privilege

Both services run without privileged container mode and enforce the `no-new-privileges` security option.

The gateway additionally:

- Runs as a non-root user.
- Drops all Linux capabilities.
- Does not request additional capabilities.
- Uses a read-only root filesystem.

PostgreSQL retains the permissions required by its official initialization process. After initialization, the main database process runs as a non-root user.

Neither service is granted access to the Docker socket or host-level administrative resources.

### Filesystem Restrictions

The gateway mounts only its configuration file from the host, using a read-only bind mount.

Application-specific writable temporary storage is provided through two explicitly configured `tmpfs` mounts:

| Mount target | Maximum size | Purpose |
| --- | --- | --- |
| `/app/.cache` | 64 MiB | Application and dependency cache |
| `/tmp` | 64 MiB | Temporary runtime files |

Both mounts use the `nosuid` and `nodev` options.

PostgreSQL uses a dedicated named volume for persistent database storage.

Host home directories, source repositories, SSH credentials, and other unrelated host resources are not mounted into either container.

### Resource Limits

Apply explicit resource limits to reduce the risk of uncontrolled resource consumption.

| Resource | Gateway | PostgreSQL |
| --- | --- | --- |
| CPU quota | 2 CPUs | 1 CPU |
| Memory limit | 2 GiB | 1 GiB |
| Additional swap allowance | None | None |
| PID limit | 256 | Default |
| Shared memory | Default | 128 MiB |

These values are initial development limits, not production capacity recommendations. They will be reassessed through workload characterization, concurrency testing, and operational monitoring.

### Credential Handling

Local development credentials are stored in an untracked `.env` file and explicitly passed only to services that require them.

The gateway master key, credential encryption salt key, and PostgreSQL password are generated independently.

PostgreSQL is initialized with SCRAM-SHA-256 authentication for both local and TCP connections.

Real provider credentials and production data are not required for the initial simulated-provider environment.

Environment variables are not considered a production-grade secret management solution. Users with sufficient Docker privileges may inspect container environment variables.

### Automated Security Verification

Runtime security requirements are protected by automated integration tests using pytest and the existing Docker CLI.

The tests verify:

- Privileged mode restrictions.
- Configured and effective `no-new-privileges` controls.
- Non-root execution of the main processes.
- Gateway capability restrictions.
- Read-only root filesystem configuration.
- Expected filesystem mounts and temporary storage configuration.
- Host port publication restrictions.
- Network membership and internal network configuration.
- CPU, memory, swap, PID, and shared memory settings.

Selected effective process controls are verified through `/proc/1/status`, rather than relying exclusively on container configuration.

Docker inspection commands retrieve specific fields instead of complete container configurations to avoid unnecessarily retrieving environment variables and credentials.

No additional Docker SDK or container orchestration testing framework is required.

## Alternatives Considered

### Default Container Configuration

Run the services with their default container permissions and networking configuration.

Rejected because it provides insufficient protection against accidental exposure, unnecessary privileges, and uncontrolled resource consumption.

### Fully Internal Network

Connect all services exclusively to an internal Docker network.

Rejected because it prevented host access in the tested environment and would restrict future external provider integrations.

The internal network remains appropriate for PostgreSQL and simulated providers.

### Uniform Security Controls Across All Services

Apply identical non-root, capability, and read-only filesystem restrictions to every container.

Rejected because different services have different initialization, persistence, and runtime requirements.

Security controls should be based on least privilege while preserving supported application behavior.

### Dedicated Virtual Machine

Run the entire development environment inside an additional dedicated virtual machine.

Deferred because it introduces operational complexity that is not currently justified for the local development scope.

The existing Docker Desktop environment, combined with explicit runtime restrictions, provides a proportionate starting point.

## Consequences

### Positive

- Reduced container privileges and host exposure.
- Restricted access to host files and administrative resources.
- Separation between externally connected and internal services.
- Bounded resource consumption.
- Automated detection of security configuration regressions.
- Reproducible and documented infrastructure security requirements.

### Negative and Trade-offs

- Read-only filesystems may require additional explicitly approved writable locations as features evolve.
- Strict mount and network assertions require updates when legitimate architectural changes are introduced.
- Resource limits may constrain throughput or concurrency.
- Gateway outbound connectivity introduces residual risks, including potential unauthorized data transmission.
- Docker access remains a privileged operation requiring a trusted development environment.

## Residual Risks and Limitations

Container isolation is not equivalent to a complete security boundary against all possible attacks.

The current controls do not eliminate risks arising from container runtime vulnerabilities, kernel vulnerabilities, compromised dependencies, or application-level security flaws.

The gateway retains outbound network access. Production deployments will require an explicit egress policy appropriate to the provider integrations and organizational security requirements.

The temporary PostgreSQL vulnerability exception documented in ADR 0002 remains applicable only to the isolated local development environment. PostgreSQL remains connected exclusively to the internal backend network.

The current PostgreSQL application credentials have elevated database privileges. Separation of initialization, migration, and runtime database roles remains subject to further evaluation.

Database transport encryption, production secret management, backup and recovery procedures, and production-grade access controls are outside the scope of this initial implementation.

The integration tests verify selected configuration and runtime properties. They do not constitute penetration testing, comprehensive vulnerability assessment, or proof of complete network isolation.

## Validation

The initial implementation was validated using Docker inspection commands, Linux process information, filesystem write checks, database authentication tests, and network connectivity checks.

The automated integration suite contains:

| Test category | Test cases |
| --- | ---: |
| Health and readiness | 3 |
| Authentication | 3 |
| Privilege and filesystem controls | 14 |
| Network isolation | 6 |
| Resource limits and temporary filesystems | 9 |
| **Total** | **35** |

All 35 integration tests passed in the local development environment.

## Follow-up Actions

- Reassess the PostgreSQL vulnerability exception before completing Phase 1.
- Review database privilege separation.
- Evaluate production secret management and transport encryption.
- Define production network and egress policies.
- Validate resource limits under realistic workloads.
- Integrate security regression checks into CI/CD.
- Reassess runtime restrictions when introducing new services or capabilities.

## Related Decisions

- [ADR 0001: Use LiteLLM as the AI Gateway](0001-use-litellm-as-the-ai-gateway.md)
- [ADR 0002: Pin and Verify Container Images](0002-pin-and-verify-container-images.md)
