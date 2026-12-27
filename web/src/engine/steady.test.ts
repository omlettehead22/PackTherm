import { describe, expect, it } from "vitest";
import { steadyFetch, within } from "./steady";

/** A download that sends its chunks `gapMs` apart, then ends, or goes silent. */
function body(chunks: number, gapMs: number, silent = false) {
  let sent = 0;
  return new ReadableStream<Uint8Array>({
    pull: (c) =>
      new Promise((done) =>
        setTimeout(() => {
          if (sent < chunks) c.enqueue(new Uint8Array([++sent]));
          else if (silent) return; // open, with nothing more
          else c.close();
          done();
        }, gapMs),
      ),
  });
}
const reply = (b: ReadableStream<Uint8Array>) => new Response(b, { headers: { "content-type": "application/wasm" } });

describe("steadyFetch (v0.13.1)", () => {
  it("lets a slow download finish, however long it takes in all", async () => {
    let bytes = 0;
    const fetcher = (async () => reply(body(6, 15))) as typeof fetch;
    const res = await steadyFetch("x", {}, { silentMs: 60, onBytes: (n) => (bytes += n), fetcher });
    expect([...new Uint8Array(await res.arrayBuffer())]).toEqual([1, 2, 3, 4, 5, 6]);
    expect(res.headers.get("content-type")).toBe("application/wasm"); // needed to compile while loading
    expect(bytes).toBe(6);
  });

  it("cuts a silent download and tries it again", async () => {
    let calls = 0;
    const fetcher = (async () => reply(++calls === 1 ? body(2, 1, true) : body(3, 1))) as typeof fetch;
    const res = await steadyFetch("x", {}, { silentMs: 30, fetcher });
    expect([...new Uint8Array(await res.arrayBuffer())]).toEqual([1, 2, 3]); // nothing left of the first try
    expect(calls).toBe(2);
  });

  it("gives up after three tries, even when the fetch ignores being aborted", async () => {
    let calls = 0;
    const fetcher = (() => (calls++, new Promise(() => {}))) as unknown as typeof fetch;
    await expect(steadyFetch("x", {}, { silentMs: 10, fetcher })).rejects.toThrow("the download stopped");
    expect(calls).toBe(3);
  });

  it("hands back an error page as it is, without trying again", async () => {
    let calls = 0;
    const fetcher = (async () => (calls++, new Response("no", { status: 404 }))) as typeof fetch;
    expect((await steadyFetch("x", {}, { fetcher })).status).toBe(404);
    expect(calls).toBe(1);
  });
});

it("within: gives up waiting, not the work", async () => {
  expect(await within(10, new Promise(() => {}), "gave up")).toBe("gave up");
  expect(await within(1000, Promise.resolve("done"), "gave up")).toBe("done");
});
