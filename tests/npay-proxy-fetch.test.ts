import assert from "node:assert/strict";
import { createServer } from "node:http";
import { describe, it } from "node:test";
import { fetchNpayProxy } from "../src/lib/npay-proxy-fetch.ts";

describe("npay proxy fetch", () => {
  it("aborts a hung proxy instead of waiting for the platform timeout", async () => {
    const server = createServer((_req, res) => {
      setTimeout(() => {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end("{}");
      }, 2000);
    });
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
    const address = server.address();
    if (!address || typeof address === "string") {
      server.close();
      throw new Error("expected TCP address");
    }

    const started = Date.now();
    await assert.rejects(() =>
      fetchNpayProxy(`http://127.0.0.1:${address.port}/product`, {}, 200),
    );
    const elapsed = Date.now() - started;
    server.close();
    assert.ok(elapsed < 1500, `timeout took ${elapsed}ms`);
  });
});
