# Changelog

All notable changes to the SoroScan Python SDK will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Query builders and pagination helpers for synchronous and asynchronous clients.
- Contract health and recent event queries, multi-contract filters, indexer
  statistics, and batch, structured and tagged event recording.
- The `soroscan` CLI, event schema validation and webhook signature verification.
- Configurable retries with backoff for transient network failures and HTTP
  502, 503 and 504 responses. Set `max_retries=0` to disable retries.
- Opt-in live integration tests against a running backend. Set
  `SOROSCAN_INTEGRATION_TEST_URL` and `SOROSCAN_INTEGRATION_API_KEY` to run them.
- A packaged `py.typed` marker and a mypy check in the Python SDK CI workflow.

### Changed

- **Breaking:** The SDK now requires Python 3.11 or later. Upgrade Python
  before installing on a 3.10 environment.
- **Breaking:** Both clients now use the backend's `/api/ingest/` routes for
  contracts, events, webhooks, indexers and recording. Set `base_url` to the
  server origin and update mocks and proxy rules to match paths such as
  `/api/ingest/contracts/` and `/api/ingest/events/`. The contract status
  endpoint remains at `/api/contract-status/`.

### Fixed

- **Breaking for exception handlers:** Both clients now raise
  `SoroScanTimeoutError` for `httpx.TimeoutException` and
  `SoroScanConnectionError` for `httpx.ConnectError` and other
  `httpx.NetworkError` failures. Catch `SoroScanNetworkError` to handle
  both SDK exceptions. The original exception is available as `__cause__`.

## [0.1.0] - 2026-02-22

### Added

- Initial release of SoroScan Python SDK
- `SoroScanClient` - Synchronous HTTP client
- `AsyncSoroScanClient` - Asynchronous HTTP client with asyncio/trio support
- Full REST API coverage:
  - Contract management (CRUD operations)
  - Event querying with flexible filtering
  - Webhook subscriptions
  - Contract statistics
  - Event recording
- Pydantic v2 models for type-safe responses:
  - `TrackedContract`
  - `ContractEvent`
  - `WebhookSubscription`
  - `ContractStats`
  - `PaginatedResponse[T]`
- Comprehensive exception hierarchy:
  - `SoroScanError` (base)
  - `SoroScanAPIError`
  - `SoroScanAuthError`
  - `SoroScanNotFoundError`
  - `SoroScanRateLimitError`
  - `SoroScanValidationError`
- Context manager support for automatic cleanup
- Python 3.10+ support
- Comprehensive test suite with >90% coverage
- Example scripts for common use cases
- Full documentation and API reference

### Dependencies

- httpx >= 0.27.0 (sync and async HTTP)
- pydantic >= 2.0.0 (data validation)

[Unreleased]: https://github.com/SoroScan/soroscan/commits/dev/sdk/python/
[0.1.0]: https://github.com/SoroScan/soroscan/commit/c4a502cb77a55404bdb8f76edbd568fd27409b4b
