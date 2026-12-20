import { describe, expect, it, vi } from "vitest";
import { ApiError, login, makeApi } from "./api";

function fakeFetch(status: number, body: unknown) {
  return vi.fn(async () => new Response(status === 204 ? null : JSON.stringify(body), { status }));
}

describe("client de l'API", () => {
  it("envoie le jeton dans Authorization", async () => {
    const fetchImpl = fakeFetch(200, []);
    vi.stubGlobal("fetch", fetchImpl);
    await makeApi({ server: "https://c.fr", token: "abc" }).listCourses();
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://c.fr/api/courses");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer abc");
    vi.unstubAllGlobals();
  });

  it("signale un 401 hors connexion et garde le message de l'API", async () => {
    vi.stubGlobal("fetch", fakeFetch(401, { detail: "Connexion requise" }));
    const onUnauthorized = vi.fn();
    const error = await makeApi({ server: "https://c.fr", token: "x" }, onUnauthorized)
      .getLearning()
      .catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe("Connexion requise");
    expect(onUnauthorized).toHaveBeenCalledOnce();
    vi.unstubAllGlobals();
  });

  it("connexion : POST /api/auth/token sans jeton", async () => {
    const fetchImpl = fakeFetch(200, { token: "t", user: { id: 1, email: "a@b.fr", is_admin: false } });
    const result = await login("https://c.fr", "a@b.fr", "secret", fetchImpl);
    expect(result.token).toBe("t");
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://c.fr/api/auth/token");
    expect((init.headers as Record<string, string>).Authorization).toBeUndefined();
  });

  it("abandonne après le délai", async () => {
    vi.useFakeTimers();
    const hanging = vi.fn(
      (_url: string, init?: RequestInit) =>
        new Promise<Response>((_, reject) =>
          init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))),
        ),
    );
    const pending = login("https://c.fr", "a", "b", hanging as unknown as typeof fetch).catch(
      (e: unknown) => e,
    );
    await vi.advanceTimersByTimeAsync(30_000);
    const error = (await pending) as ApiError;
    expect(error.status).toBe(0);
    expect(error.message).toMatch(/ne répond pas/);
    vi.useRealTimers();
  });

  it("serveur injoignable : message clair", async () => {
    const failing = vi.fn(async () => {
      throw new TypeError("Network request failed");
    });
    const error = await login("https://c.fr", "a", "b", failing).catch((e: unknown) => e);
    expect((error as ApiError).status).toBe(0);
  });
});
