# ADR 0002: Pin and Verify Container Images

- **Status:** Accepted
- **Date:** 2026-12-31

## Context

The Enterprise AI Gateway relies on third-party container images for its infrastructure and platform services.

Container images introduce software supply chain risks, including:

- Compromised upstream repositories and build pipelines.
- Malicious or unauthorized image replacements.
- Mutable image tags.
- Vulnerable operating system packages and application dependencies.
- Insufficient artifact provenance and traceability.
- Unexpected changes between development and deployment environments.

These risks must be addressed without introducing unnecessary operational complexity or significantly delaying platform development.

## Decision

All third-party container images must be sourced from trusted registries and pinned using an explicit version tag and an immutable SHA-256 digest.

The following reference format will be used:

```text
registry/repository:version@sha256:<digest>
```

Mutable tags, including `latest`, must not be used as standalone deployment references.

Multi-platform image index digests are preferred to preserve portability. Security and functional validation must be performed for each supported deployment architecture.

### Image Verification Policy

Before introducing or updating a container image:

1. Identify the official publisher and distribution registry.
2. Review the selected release and relevant security advisories.
3. Retrieve the image digest directly from the registry.
4. Validate the digest format and target platform.
5. Inspect available build provenance and Software Bill of Materials (SBOM).
6. Verify cryptographic signatures when a supported signing mechanism is available.
7. Scan the selected image for known vulnerabilities.
8. Evaluate and document unresolved security findings.
9. Perform functional validation before approving the image for its intended environment.

Signature verification must validate the expected signer identity and trusted issuer, not merely the existence of a valid signature.

Security checks must not be bypassed to obtain a successful verification result.

### Vulnerability Management Policy

Critical vulnerabilities block image approval by default.

Exceptions require an explicit, documented risk assessment, including:

- Affected components and vulnerability severity.
- Known or unknown applicability to the deployed workload.
- Compensating security controls.
- Permitted deployment environments.
- Review deadlines and remediation conditions.

High-severity findings must be evaluated according to their applicability, exposure, exploitability, and available remediation options.

A scanner finding must not be classified as a false positive without supporting evidence.

The absence of detected vulnerabilities does not guarantee that an image is secure.

## Initial Image Selection

The following images have been selected as initial development candidates.

| Component | Version | Registry | Target platform |
|---|---|---|---|
| LiteLLM Proxy | v1.116.0 | GitHub Container Registry | linux/amd64 |
| PostgreSQL | 17.12-alpine | Docker Hub Official Images | linux/amd64 |

The exact image references will be recorded in the Docker Compose configuration.

### LiteLLM Proxy

The following checks have been completed:

- Image availability and architecture compatibility.
- Immutable image digest retrieval and format validation.
- Build provenance inspection.
- Vulnerability scanning using Docker Scout.
- Keyless signature verification using Sigstore Cosign.

Signature verification succeeded using the expected GitHub Actions workflow identity:

```text
https://github.com/BerriAI/project-releaser/.github/workflows/release.yml@refs/heads/main
```

Expected OIDC issuer:

```text
https://token.actions.githubusercontent.com
```

The verification process validated the signature, certificate trust chain, expected signing identity, image digest, and transparency log evidence.

Docker Scout reported no critical or high-severity findings for the inspected linux/amd64 image.

These results represent a point-in-time assessment.

Initial runtime hardening and functional validation have been completed, as documented in [ADR 0003](0003-enforce-container-runtime-isolation.md).

Security advisory reassessment and end-to-end LLM request validation remain pending.

### PostgreSQL

Both Debian-based and Alpine-based PostgreSQL 17.12 images were evaluated.

| Metric | Debian | Alpine |
|---|---:|---:|
| Detected packages | 204 | 66 |
| Critical findings | 8 | 4 |
| High findings | 43 | 33 |
| Reported image size | 167 MB | 120 MB |

The Alpine variant was selected as the preferred development candidate because it presents fewer detected packages and vulnerability findings.

All reported critical and high-severity findings in the Alpine variant were associated with the Go standard library, apparently included in the `gosu` utility.

The applicability of these vulnerabilities to the compiled binary has not been fully established.

Independent cryptographic signature verification of the PostgreSQL image has not been completed.

### Temporary Risk Acceptance

A temporary exception has been accepted for PostgreSQL 17.12-alpine.

**Scope:** Isolated local development only.

**Justification:** The image originates from the Docker Official Images repository, is pinned by digest, and presents fewer detected vulnerability findings than the evaluated Debian-based alternative. The remaining findings are concentrated in a single detected component, but their applicability has not been conclusively established.

**Required compensating controls:**

- No privileged container execution.
- No Docker socket access.
- No sensitive host filesystem mounts.
- No published PostgreSQL port.
- PostgreSQL connected exclusively to the internal backend network.
- No direct external network access from PostgreSQL.
- Gateway HTTP endpoint published exclusively on the host loopback interface.
- No real business data or production credentials.
- Minimum required runtime privileges.

The network architecture was refined during implementation to support
host connectivity and future external LLM provider integrations.

The gateway is connected to both the frontend and backend networks,
while PostgreSQL remains connected exclusively to the internal backend
network.

Gateway outbound connectivity introduces additional residual risk.
A compromised gateway could potentially access database resources and
transmit information externally.

This architectural refinement and its compensating controls are
documented in [ADR 0003](0003-enforce-container-runtime-isolation.md).

**Review deadline:** Before completion of Phase 1 — Core AI Gateway.

The exception must also be reviewed whenever new security advisories, corrected upstream images, or relevant vulnerability information become available.

This exception does not authorize production deployment and does not classify the reported vulnerabilities as false positives.

## Alternatives Considered

### Mutable Image Tags

Use tags such as `latest` or major-version tags without immutable digests.

**Rejected:** Mutable references introduce unexpected changes and reduce deployment reproducibility.

### Version Tags Without Digests

Use explicit version tags without digest pinning.

**Rejected:** Version tags improve traceability but can still be reassigned to different artifacts.

### Custom-Built Infrastructure Images

Build and maintain custom images for all infrastructure components.

**Rejected for the current scope:** This introduces additional maintenance, build pipeline responsibilities, and software supply chain risks.

### Additional Dedicated Virtual Machine

Run the development platform inside a separate virtual machine.

**Deferred:** Additional isolation may be valuable for higher-risk workloads, but the existing Docker Desktop environment, combined with runtime hardening, is considered proportionate to the current local development scope.

## Consequences

### Positive

- Improved deployment reproducibility.
- Reduced exposure to unexpected upstream image changes.
- Improved artifact integrity and traceability.
- Explicit and auditable security decisions.
- Controlled dependency upgrades.
- A foundation for automated software supply chain security controls.

### Negative

- Image updates require explicit review and approval.
- Digest pinning does not automatically provide security updates.
- Signature verification availability varies between publishers.
- Vulnerability scanners may report incomplete or non-applicable findings.
- Security assessments require periodic reevaluation.

## Limitations

Digest pinning guarantees artifact identity, not artifact safety.

A valid signature establishes cryptographic authenticity relative to the configured trust policy, but does not guarantee that the upstream build pipeline has not been compromised.

Build provenance provides traceability but must not be treated as independently verified evidence unless its authenticity has been established.

Vulnerability scanning cannot guarantee the absence of malicious code or undisclosed vulnerabilities.

Container isolation reduces host exposure but does not eliminate the possibility of container escapes or vulnerabilities in the underlying runtime.

## Future Work

- Automate image reference validation.
- Integrate vulnerability scanning into CI/CD.
- Automate signature verification where supported.
- Introduce controlled dependency update workflows.
- Define machine-readable vulnerability exception policies when justified.
- Establish recurring security reassessment.
- Continuously reassess container runtime hardening as platform capabilities evolve.

## Related Decisions

- [ADR 0003: Enforce Container Runtime Isolation](0003-enforce-container-runtime-isolation.md)

## References

- [Docker — Image Digests](https://docs.docker.com/dhi/core-concepts/digests/)
- [Docker — Build Attestations](https://docs.docker.com/build/metadata/attestations/)
- [Docker Scout](https://docs.docker.com/scout/)
- [Sigstore Cosign](https://github.com/sigstore/cosign)
- [LiteLLM](https://github.com/BerriAI/litellm)
- [PostgreSQL Official Docker Image](https://github.com/docker-library/postgres)
- [Gosu](https://github.com/tianon/gosu)
- [Gosu Security Policy](https://github.com/tianon/gosu/security)
