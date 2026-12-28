# ADR 0009: API Versioning for `/v1` and `/api/ingest`

## Status

Accepted

## Context

SoroScan currently serves several API surfaces with different consumers and contracts:

- `/api/ingest/*` is the broad Django REST Framework API used by the dashboard and Python SDK.
- `/v1/*` is the cursor-based, camelCase API consumed by the TypeScript SDK.
- Existing unversioned routes outside those prefixes provide compatibility for older clients and internal integrations.

Without explicit boundaries, new endpoints risk introducing a third response convention or changing a contract relied
on by existing clients. Pagination and error formats also differ between the REST API families.

## Alternatives Considered

### One shared API

Use a single route family and response format for the dashboard and all SDKs. This would reduce duplication, but would
require migrating existing consumers and reconciling their page-based and cursor-based pagination needs.

### `/v1` only

Move every consumer to `/v1`. This would give the API one public contract, but would require migrating dashboard-only
features and the Python SDK before the existing DRF endpoints could be retired.

### Keep both API families

Keep the broad DRF API for dashboard and Python SDK needs while maintaining the narrower, stable cursor API for
TypeScript SDK consumers. This preserves current clients while establishing clear ownership for future endpoints.

## Decision

We will maintain both `/api/ingest/*` and `/v1/*`, with the following ownership rules:

- New SDK-facing endpoints belong under `/v1`; the TypeScript SDK uses this surface.
- Dashboard-only endpoints belong under `/api/ingest`; the dashboard and Python SDK continue to use its DRF contract.
- Existing unversioned legacy routes are frozen: do not add new endpoints or features to them. Keep their current
  behavior for compatibility unless a separately reviewed deprecation or migration plan changes it.

### Pagination and errors

- `/api/ingest/*` uses page-number pagination where enabled: `page` and `page_size` query parameters, and the DRF
  response envelope (`count`, `next`, `previous`, and `results`). Errors use standard DRF response bodies, typically
  `detail` or field-keyed validation messages.
- `/v1/*` uses cursor pagination for list endpoints: `first`, `after`, and `before` parameters, with camelCase response
  fields such as `items`, `pageInfo`, and `totalCount`. New `/v1` endpoints should return JSON errors with `code` and
  `message` (and optional `details`). Existing endpoint-specific error bodies remain compatible; the TypeScript SDK
  normalizes `code`/`error` and `message`/`detail` fields into `SoroScanError`.
- Legacy unversioned routes retain their existing pagination and error behavior. Do not assume either of the above
  envelopes applies to them.

## Consequences

### Positive

- Contributors have a clear home for new SDK-facing and dashboard-only endpoints.
- Existing clients keep their current pagination and error contracts.
- API changes can be reviewed against the appropriate consumer contract instead of inventing a new one per endpoint.

### Negative

- SoroScan must continue to maintain two REST API contracts and their documentation.
- Legacy routes remain a compatibility burden until a deliberate deprecation plan is approved.

## Implementation Notes

- `django-backend/soroscan/urls.py` mounts the two API prefixes.
- `django-backend/soroscan/v1/` implements the TypeScript SDK-facing API.
- `django-backend/soroscan/ingest/` implements the DRF API.
- `sdk/typescript/src/client.ts` consumes `/v1` and maps API errors to SDK error classes.
- `docs/api-overview.md` summarizes the public API boundaries.

## Related Decisions

- [ADR 0002: GraphQL vs REST API Tradeoffs](0002-graphql-vs-rest.md)
