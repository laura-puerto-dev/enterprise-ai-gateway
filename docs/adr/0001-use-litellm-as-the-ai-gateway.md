# ADR 0001: Use LiteLLM Proxy as the AI Gateway

## Status

Accepted

## Date

2026-12-30

## Context

The platform requires a centralized access layer between internal AI applications and multiple LLM providers.

The gateway must support the following requirements:

- Unified API for heterogeneous LLM providers.
- Centralized provider credential management.
- Application-level authentication and authorization.
- Team-level access policies and usage limits.
- Cost attribution and budget management.
- Model routing, retries, and fallbacks.
- Integration with operational observability tools.

Implementing these capabilities from scratch would introduce significant development and maintenance effort, particularly around provider-specific API behavior, authentication, usage accounting, and failure handling.

The project aims to focus on enterprise AI platform engineering rather than reimplementing existing gateway capabilities.

## Considered Alternatives

### 1. Build a custom AI Gateway using FastAPI

Implement a dedicated Python service responsible for provider abstraction, authentication, cost tracking, routing, and policy enforcement.

**Advantages:**

- Full control over implementation and behavior.
- Maximum flexibility for custom business requirements.
- No dependency on an existing AI Gateway implementation.

**Disadvantages:**

- Significant implementation and maintenance effort.
- Responsibility for provider-specific API compatibility.
- Increased security and reliability risks.
- Duplication of existing gateway capabilities.

### 2. Use LiteLLM Proxy

Adopt LiteLLM Proxy as a self-hosted AI Gateway and extend its native capabilities only when necessary.

**Advantages:**

- Unified OpenAI-compatible API.
- Existing integrations with multiple LLM providers.
- Native virtual keys, budgets, rate limits, and spend tracking.
- Built-in routing, load balancing, retries, and fallbacks.
- Existing observability integrations.
- Reduced implementation effort.

**Disadvantages:**

- Dependency on an external open-source project.
- Potential behavioral changes between releases.
- Limited control over internal implementation.
- Some governance and operational capabilities require an Enterprise license.

### 3. Use a general-purpose API Gateway

Adopt a general-purpose API Gateway with AI-specific extensions where available.

**Advantages:**

- Established API management and traffic control capabilities.
- Potential integration with existing enterprise infrastructure.
- Mature networking and security features, depending on the selected product.

**Disadvantages:**

- LLM-specific capabilities vary between products.
- Potential need for additional components or custom integrations.
- Additional complexity for the initial project scope.

## Decision

Use LiteLLM Proxy as the core AI Gateway.

The initial implementation will prioritize the open-source edition and its native capabilities.

LiteLLM Proxy will run as an independent containerized service. PostgreSQL will provide persistent storage for supported gateway state and management capabilities.

Internal applications will interact directly with the gateway through its OpenAI-compatible API.

A custom application layer will not be introduced in front of LiteLLM unless a concrete requirement justifies it.

Python components will be introduced selectively for platform automation, simulated providers, integration testing, model evaluation, and capabilities not adequately addressed by the gateway.

## Consequences

### Positive

- Reduced duplication of existing functionality.
- Faster delivery of core platform capabilities.
- Greater focus on enterprise governance, FinOps, reliability, and operations.
- Reduced coupling between internal applications and individual LLM providers.
- Ability to validate platform behavior through reproducible integration tests.

### Negative and Trade-offs

- The platform inherits LiteLLM's implementation constraints and limitations.
- Gateway upgrades require compatibility and regression testing.
- Security vulnerabilities in LiteLLM may affect the platform.
- Some advanced capabilities may require commercial licensing or alternative implementations.
- API compatibility does not guarantee functional equivalence between models.
- Centralizing LLM access introduces a critical dependency on gateway availability.

## Validation

The decision will be validated incrementally through the following scenarios:

- Successful requests through the unified gateway API.
- Authentication and authorization using virtual keys.
- Model access restrictions and team isolation.
- Cost attribution and budget enforcement.
- Rate limiting under concurrent requests.
- Routing, retries, and fallbacks under simulated provider failures.
- Functional compatibility checks for fallback models.
- Operational metrics collection and alert generation.

Documented capabilities will not be considered verified until their behavior has been tested against the selected LiteLLM version.

Any limitations, licensing restrictions, or unexpected behavior discovered during implementation will be documented.

## References

- [LiteLLM Documentation](https://docs.litellm.ai/)
- [LiteLLM Gateway Architecture](https://docs.litellm.ai/docs/proxy/architecture)
- [LiteLLM Virtual Keys](https://docs.litellm.ai/docs/proxy/virtual_keys)
- [LiteLLM Budgets and Spend Limits](https://docs.litellm.ai/docs/proxy/ai_tool_budgets)
- [LiteLLM Enterprise Features](https://docs.litellm.ai/docs/enterprise)
