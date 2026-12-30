import { describe, expect, it, vi } from "vitest";
import { safeNext } from "@/components/LoginView";
import { _requestForTests, api, fetchHealth } from "./api";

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
    expect(safeNext("/\\evil.example")).toBe("/");
    expect(safeNext("/login")).toBe("/");
  });
});

describe("shareUrl", () => {
  it("construit le lien de partage sur le site", async () => {
    const { shareUrl } = await import("./api");
    expect(shareUrl("a-b_c", "https://cursus.test")).toBe("https://cursus.test/partage/a-b_c");
  });
});

describe("generateLevel", () => {
  it("lance la génération d'un niveau en POST", async () => {
    const { api } = await import("./api");
    let seen: { url: string; method?: string } | undefined;
    vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
      seen = { url, method: init?.method };
      return new Response(JSON.stringify({ id: 3 }), { status: 202 });
    });
    try {
      await api.generateLevel(3, 7);
    } finally {
      vi.unstubAllGlobals();
    }
    expect(seen?.method).toBe("POST");
    expect(seen?.url).toMatch(/\/api\/courses\/3\/levels\/7\/generate$/);
  });
});

describe("markSeen", () => {
  it("marque le résumé vu par un POST explicite (204 sans corps)", async () => {
    let seen: { url: string; method?: string } | undefined;
    vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
      seen = { url, method: init?.method };
      return new Response(null, { status: 204 });
    });
    try {
      expect(await api.markSeen(12)).toBeUndefined();
    } finally {
      vi.unstubAllGlobals();
    }
    expect(seen?.method).toBe("POST");
    expect(seen?.url).toMatch(/\/api\/lessons\/12\/seen$/);
  });
});

describe("cadrage", () => {
  const capture = () => {
    const bodies: unknown[] = [];
    vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
      bodies.push(JSON.parse(String(init?.body)));
      return new Response("{}");
    });
    return bodies;
  };

  it("envoie toute la discussion, la demande de terminer et les sources choisies", async () => {
    const bodies = capture();
    await api.frameCourse("Le jazz", [{ role: "user", content: "Pour jouer" }], true);
    await api.frameCourse("Le jazz", [], false, [3, 7]);
    expect(bodies[0]).toEqual({
      topic: "Le jazz",
      messages: [{ role: "user", content: "Pour jouer" }],
      finish: true,
      document_ids: [],
    });
    expect(bodies[1]).toEqual({ topic: "Le jazz", messages: [], finish: false, document_ids: [3, 7] });
    vi.unstubAllGlobals();
  });

  it("transmet le résumé à la création, ou null s'il est vide", async () => {
    const bodies = capture();
    const base = { topic: "Le jazz", level: "debutant", levelEnd: "expert" } as const;
    await api.createCourse({ ...base, brief: "  - Harmonie\n" });
    await api.createCourse({ ...base, brief: "   " });
    await api.createCourse(base);
    expect(bodies.map((b) => (b as { brief: unknown }).brief)).toEqual(["- Harmonie", null, null]);
    vi.unstubAllGlobals();
  });
});

describe("importUrl", () => {
  it("envoie l'adresse de la page en POST JSON", async () => {
    let seen: { url: string; method?: string; body?: unknown } | undefined;
    vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
      seen = { url, method: init?.method, body: JSON.parse(String(init?.body)) };
      return new Response(JSON.stringify({ id: 5, source_url: "https://exemple.fr/" }), { status: 201 });
    });
    try {
      const doc = await api.importUrl("https://exemple.fr/");
      expect(doc.source_url).toBe("https://exemple.fr/");
    } finally {
      vi.unstubAllGlobals();
    }
    expect(seen?.method).toBe("POST");
    expect(seen?.url).toMatch(/\/api\/documents\/url$/);
    expect(seen?.body).toEqual({ url: "https://exemple.fr/" });
  });
});
