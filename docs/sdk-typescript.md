# TypeScript SDK

The **@soroscan/sdk** is the official TypeScript/JavaScript client for SoroScan. It is designed to work in both
server-side (Node.js) and client-side (Browser, React, Vite) environments.

## Installation

```bash
npm install @soroscan/sdk
# or
yarn add @soroscan/sdk
```

## Basic Usage

### Client Setup

```typescript
import { SoroScanClient } from "@soroscan/sdk";

const client = new SoroScanClient({
  baseUrl: "https://api.soroscan.io",
  apiKey: "your-api-key", // optional for public endpoints
});
```

### Fetching Events

```typescript
const events = await client.getEvents({
  contractId: "CCAAA...",
  eventType: "transfer",
  first: 50,
});

for (const event of events.items) {
  console.log(`[${event.ledger}] ${event.type}: ${event.txHash}`);
}

const event = await client.getEvent("123");
console.log(event.contractId, event.value);
```

`getEvent(id)` retrieves one event by its database id and returns a `ContractEvent`.
An unknown id throws `SoroScanNotFoundError`.

### Managing Tracked Contracts

The following methods require authentication with an API key:

```typescript
const contract = await client.createContract({
  contractId: "CCAAA...",
  name: "Example token",
  network: "mainnet",
  contractType: "token",
});

const updated = await client.updateContract(contract.id, {
  name: "Renamed token",
});

await client.deleteContract(contract.id);
```

`updateContract` and `deleteContract` are restricted to the contract owner or
staff. Invalid contract data throws `SoroScanValidationError`; missing records
throw `SoroScanNotFoundError`.

## Advanced Features

### Recording a Plain Event

`recordEvent` submits a single event using a 32-byte SHA-256 payload hash encoded as 64 hexadecimal characters.

```typescript
const result = await client.recordEvent({
  contractId: "CCAAA...",
  eventType: "transfer",
  payloadHash: "a".repeat(64),
});

console.log(result.status, result.txHash, result.transactionStatus);
```

Invalid hashes and values outside the backend's field length limits throw `SoroScanValidationError`. A transaction
rejected by the Soroban contract is returned with `status: "failed"` and its `error` details.

### Webhook Subscriptions

```typescript
const webhook = await client.createWebhook({
  url: "https://your-app.com/api/webhook",
  triggers: ["event.created", "transaction.success"],
  contractId: "CCAAA...",
});

console.log(`Webhook secret for verification: ${webhook.secret}`);
```

#### Webhook methods

Webhook operations use the same names in the TypeScript and Python SDKs (camelCase in TypeScript,
snake_case in Python).

| Operation | TypeScript SDK | Python SDK |
| --- | --- | --- |
| List webhooks | `listWebhooks()` | `list_webhooks()` |
| Get a webhook | `getWebhook(webhookId)` | `get_webhook(webhook_id)` |
| Create a webhook | `createWebhook(...)` | `create_webhook(...)` |
| Update a webhook | `updateWebhook(webhookId, ...)` | `update_webhook(webhook_id, ...)` |
| Delete a webhook | `deleteWebhook(webhookId)` | `delete_webhook(webhook_id)` |
| Test a webhook | `testWebhook(webhookId)` | `test_webhook(webhook_id)` |

`subscribeWebhook()` is deprecated; use `createWebhook()` instead. The old name remains available
as a thin alias and delegates to `createWebhook()`.

### Async Iteration (Pagination)

```typescript
let after: string | null = null;

do {
  const page = await client.getEvents({ first: 100, after });
  // Process events...
  after = page.pageInfo.hasNextPage ? page.pageInfo.endCursor : null;
} while (after);
```

### Paginator state helpers

The stateful `Paginator` also provides `hasPreviousPage(): boolean`, which is `true` after page 1 has been loaded and
the current page is later than page 1. `reset(): void` clears its current page, cursor history, and page number while
retaining its fetcher and base parameters, so the next `nextPage()` call fetches page 1 again.

On a configured `Paginator` instance:

```typescript
const canGoBack = paginator.hasPreviousPage();
paginator.reset();
```

### Tagged Events (SC-24)

You can submit events classified by up to 4 tags to support efficient event category indexing:

```typescript
const response = await client.recordTaggedEvent({
  contractId: "CCAAA...",
  eventType: "transfer",
  payloadHash: "a".repeat(64),
  tags: ["defi", "token"],
});

console.log(`Status: ${response.status}, tags: ${response.tags.join(", ")}`);
```

### Contract Statistics (SC-42)

`getContractStats(contractId)` returns aggregate statistics for a tracked contract as a typed
`ContractStats` object. The argument is the contract's **database id** (the `{id}` used by
`GET /api/ingest/contracts/{id}/stats/`), not its Stellar address. The returned `contractId`
field is the Stellar address reported by the API.

```typescript
import { SoroScanClient, type ContractStats } from "@soroscan/sdk";

const stats: ContractStats = await client.getContractStats("42");

console.log(stats.contractId);       // Stellar address
console.log(stats.totalEvents);      // number of indexed events
console.log(stats.uniqueEventTypes); // distinct event types
console.log(stats.latestLedger);     // number | null
console.log(stats.lastActivity);     // ISO date string | null
```

Errors use the standard SDK error classes: an unknown contract id throws `SoroScanNotFoundError`
(HTTP 404), and a malformed response throws `SoroScanValidationError`.

## Features

- **Strict Typing**: Full TypeScript support for all request and response shapes.
- **Zero Dependencies**: Uses native `fetch` API for a minimal footprint.
- **Dual Build**: Supports both ESM and CJS modules.
- **React/Vite Friendly**: Ready for modern frontend frameworks.

## Error Handling

```typescript
import { SoroScanError } from "@soroscan/sdk";

try {
  await client.getContract({ contractId: "INVALID" });
} catch (err) {
  if (err instanceof SoroScanError) {
    console.error(`API Error: ${err.message} (Status: ${err.statusCode})`);
  }
}
```

For more details, see the [TypeScript SDK README](https://github.com/Harbduls/soroscan/tree/main/sdk/typescript).

If you want to add or maintain SDK methods, use the [SDK Development Guide](./contributing/sdk-development.md) and the
comprehensive [SDK & Library Development Guide](./sdk/sdk-development-guide.md).
