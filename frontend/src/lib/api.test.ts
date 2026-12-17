import { describe, expect, it } from "vitest";
import { safeNext } from "@/components/LoginView";
import { _requestForTests, fetchHealth } from "./api";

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

describe("request", () => {
  it("envoie le cookie de session", async () => {
    let seen: RequestInit | undefined;
    const fetchImpl = (async (_url: string, init?: RequestInit) => {
      seen = init;
      return new Response("[]");
    }) as typeof fetch;
    await _requestForTests("/api/courses", undefined, fetchImpl);
    expect(seen?.credentials).toBe("include");
  });

  it("renvoie le message d'erreur de l'API", async () => {
    const fetchImpl = (async () =>
      new Response(JSON.stringify({ detail: "Connexion requise" }), { status: 401 })) as typeof fetch;
    await expect(_requestForTests("/api/courses", undefined, fetchImpl)).rejects.toMatchObject({
      status: 401,
      message: "Connexion requise",
    });
  });
});

describe("safeNext", () => {
  it("n'accepte que des chemins internes", () => {
    expect(safeNext("/courses/3")).toBe("/courses/3");
    expect(safeNext(null)).toBe("/");
    expect(safeNext("https://evil.example")).toBe("/");
    expect(safeNext("//evil.example")).toBe("/");
    expect(safeNext("/login")).toBe("/");
  });
});

describe("shareUrl", () => {
  it("construit le lien de partage sur le site", async () => {
    const { shareUrl } = await import("./api");
    expect(shareUrl("a-b_c", "https://cursus.test")).toBe("https://cursus.test/partage/a-b_c");
  });
});
