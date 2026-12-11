import { describe, expect, it } from "vitest";
import { fetchHealth } from "./api";

describe("fetchHealth", () => {
  it("renvoie l'état de l'API", async () => {
    const fetchImpl = (async () =>
      new Response(JSON.stringify({ status: "ok", database: true }))) as typeof fetch;
    expect(await fetchHealth({ baseUrl: "http://api", fetchImpl })).toEqual({
      status: "ok",
      database: true,
    });
  });

  it("renvoie null si l'API est injoignable", async () => {
    const fetchImpl = (async () => {
      throw new Error("down");
    }) as typeof fetch;
    expect(await fetchHealth({ baseUrl: "http://api", fetchImpl })).toBeNull();
  });

  it("renvoie null sur une erreur HTTP", async () => {
    const fetchImpl = (async () => new Response("", { status: 500 })) as typeof fetch;
    expect(await fetchHealth({ baseUrl: "http://api", fetchImpl })).toBeNull();
  });

  it("abandonne après le délai si l'API ne répond pas", async () => {
    const fetchImpl = ((_url: string, init?: RequestInit) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => reject(new Error("aborted")));
      })) as typeof fetch;
    expect(await fetchHealth({ baseUrl: "http://api", fetchImpl, timeoutMs: 20 })).toBeNull();
  });
});
