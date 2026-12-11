import { describe, expect, it } from "vitest";
import { fetchHealth } from "./api";

describe("fetchHealth", () => {
  it("renvoie l'état de l'API", async () => {
    const fake = (async () =>
      new Response(JSON.stringify({ status: "ok", database: true }))) as typeof fetch;
    expect(await fetchHealth("http://api", fake)).toEqual({ status: "ok", database: true });
  });

  it("renvoie null si l'API est injoignable", async () => {
    const fake = (async () => {
      throw new Error("down");
    }) as typeof fetch;
    expect(await fetchHealth("http://api", fake)).toBeNull();
  });

  it("renvoie null sur une erreur HTTP", async () => {
    const fake = (async () => new Response("", { status: 500 })) as typeof fetch;
    expect(await fetchHealth("http://api", fake)).toBeNull();
  });
});
