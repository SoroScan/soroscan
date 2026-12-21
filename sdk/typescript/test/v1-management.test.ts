import { afterEach, describe, expect, it, vi } from "vitest";
import {
  SoroScanClient,
  SoroScanNotFoundError,
} from "../src/client.js";
import type { Contract, ContractEvent } from "../src/types.js";

const BASE_URL = "https://api.soroscan.io";
const CONTRACT_ID = "C" + "A".repeat(55);

function mockJson(body: unknown, status = 200): void {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      })
    )
  );
}

function makeClient(): SoroScanClient {
  return new SoroScanClient({
    baseUrl: BASE_URL,
    apiKey: "test-key",
    maxRetries: 0,
  });
}

const event: ContractEvent = {
  id: "123",
  ledger: 42,
  ledgerClosedAt: "2025-01-01T00:00:00Z",
  txHash: "a".repeat(64),
  contractId: CONTRACT_ID,
  type: "transfer",
  topics: [{ type: "symbol", value: "transfer" }],
  value: { amount: 10 },
  inSuccessfulContractCall: true,
  pagingToken: "42-0",
};

const contract: Contract = {
  id: CONTRACT_ID,
  network: "mainnet",
  type: "token",
  wasmHash: "",
  creator: "",
  createdAt: "2025-01-01T00:00:00Z",
  createdLedger: 0,
  lastActivityAt: null,
  totalEvents: 0,
  spec: null,
  verified: false,
  verifiedAt: null,
  sourceCode: null,
  label: "Example token",
};

describe("v1 event and contract methods", () => {
  afterEach(() => vi.restoreAllMocks());

  it("gets one event by id", async () => {
    mockJson(event);

    const result: ContractEvent = await makeClient().getEvent("123");

    expect(result).toEqual(event);
    const [url, init] = (fetch as ReturnType<typeof vi.fn>).mock
      .calls[0] as [string, RequestInit];
    expect(url).toBe(`${BASE_URL}/v1/events/123`);
    expect(init.method).toBe("GET");
  });

  it("maps a missing event response to SoroScanNotFoundError", async () => {
    mockJson({ code: "NOT_FOUND", message: "Event not found" }, 404);
    await expect(makeClient().getEvent("999")).rejects.toBeInstanceOf(
      SoroScanNotFoundError
    );
  });

  it("creates and updates contracts using the v1 camelCase API", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify(contract), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ ...contract, label: "Renamed" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );
    vi.stubGlobal("fetch", fetchMock);
    const client = makeClient();

    expect(
      await client.createContract({
        contractId: CONTRACT_ID,
        name: "Example token",
        contractType: "token",
      })
    ).toEqual(contract);
    expect(
      await client.updateContract(CONTRACT_ID, { name: "Renamed" })
    ).toEqual({ ...contract, label: "Renamed" });

    expect(fetchMock.mock.calls[0]?.[0]).toBe(`${BASE_URL}/v1/contracts`);
    expect(fetchMock.mock.calls[1]?.[0]).toBe(
      `${BASE_URL}/v1/contracts/${CONTRACT_ID}`
    );
    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({
      method: "POST",
      body: JSON.stringify({
        contractId: CONTRACT_ID,
        name: "Example token",
        contractType: "token",
      }),
    });
    expect(fetchMock.mock.calls[1]?.[1]).toMatchObject({
      method: "PATCH",
      body: JSON.stringify({ name: "Renamed" }),
    });
  });

  it("deletes a contract", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(makeClient().deleteContract(CONTRACT_ID)).resolves.toBeUndefined();
    expect(fetchMock.mock.calls[0]?.[0]).toBe(
      `${BASE_URL}/v1/contracts/${CONTRACT_ID}`
    );
    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({ method: "DELETE" });
  });
});
