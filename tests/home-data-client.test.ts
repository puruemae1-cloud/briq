import assert from "node:assert/strict";
import { describe, it, beforeEach } from "node:test";
import {
  loadHomeData,
  resetHomeDataClientForTests,
} from "../src/lib/home-data-client.ts";

describe("homepage data client", () => {
  beforeEach(() => {
    resetHomeDataClientForTests();
  });

  it("shares one in-flight request across rails", async () => {
    let calls = 0;
    globalThis.fetch = (async () => {
      calls += 1;
      await new Promise((resolve) => setTimeout(resolve, 30));
      return new Response(
        JSON.stringify({
          bicester: [{ id: "bo-1" }],
          flannels: [{ id: "fl-1" }],
          signature: [{ id: "sig-1" }],
          newItems: [{ id: "new-1" }],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const [a, b, c] = await Promise.all([
      loadHomeData(),
      loadHomeData(),
      loadHomeData(),
    ]);
    assert.equal(calls, 1);
    assert.equal(a.bicester?.[0]?.id, "bo-1");
    assert.equal(b.flannels?.[0]?.id, "fl-1");
    assert.equal(c.signature?.[0]?.id, "sig-1");
  });

  it("retries a failed homepage payload and then recovers", async () => {
    let calls = 0;
    globalThis.fetch = (async () => {
      calls += 1;
      if (calls < 3) {
        return new Response("nope", { status: 503 });
      }
      return new Response(
        JSON.stringify({ bicester: [{ id: "bo-2" }], flannels: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const data = await loadHomeData();
    assert.equal(calls, 3);
    assert.equal(data.bicester?.[0]?.id, "bo-2");
  });
});
