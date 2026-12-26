/**
 * Client de l'API Cursus pour l'app : même API que le site, connexion par jeton
 * (`Authorization: Bearer`, POST /api/auth/token). Les types viennent du site (frontend/src/lib).
 */

import type {
  CardGrade,
  CardReview,
  Course,
  CourseSummary,
  DeckSummary,
  Flashcard,
  LearningStats,
  Lesson,
  User,
  AnswerResult,
} from "@shared/api";

export type {
  CardGrade,
  CardReview,
  Course,
  CourseSummary,
  DeckSummary,
  Flashcard,
  LearningStats,
  Lesson,
  User,
  AnswerResult,
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export type Connection = { server: string; token: string | null };

/** Délai d'un appel : sans lui, `fetch` peut attendre sans fin sur un réseau instable. */
export const TIMEOUT_MS = 30_000;

/** Appel de l'API ; `onUnauthorized` est appelé sur un 401 hors des routes de connexion. */
export async function request<T>(
  conn: Connection,
  path: string,
  init: RequestInit = {},
  onUnauthorized?: () => void,
  fetchImpl: typeof fetch = fetch,
): Promise<T> {
  let response: Response;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    response = await fetchImpl(`${conn.server}${path}`, {
      signal: controller.signal,
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(conn.token ? { Authorization: `Bearer ${conn.token}` } : {}),
        ...(init.headers as Record<string, string> | undefined),
      },
    });
  } catch {
    throw new ApiError(
      0,
      controller.signal.aborted
        ? "Le serveur ne répond pas. Réessaie dans un instant."
        : "Serveur injoignable. Vérifie l'adresse et ta connexion.",
    );
  } finally {
    clearTimeout(timer);
  }
  if (response.status === 401 && !path.startsWith("/api/auth/")) onUnauthorized?.();
  if (!response.ok) {
    let detail = `Erreur ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* corps non JSON : message générique */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Méthodes de l'API utilisées par l'app, liées à une connexion. */
export function makeApi(conn: Connection, onUnauthorized?: () => void) {
  const call = <T>(path: string, init?: RequestInit) => request<T>(conn, path, init, onUnauthorized);
  const post = <T>(path: string, body?: unknown) =>
    call<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
  return {
    me: () => call<User>("/api/auth/me"),
    logout: () => post<void>("/api/auth/logout"),
    listCourses: () => call<CourseSummary[]>("/api/courses"),
    getCourse: (id: number) => call<Course>(`/api/courses/${id}`),
    getLesson: (id: number) => call<Lesson>(`/api/lessons/${id}`),
    /** L'auteur fait écrire une étape par l'IA (en arrière-plan : suivre `generating`). */
    generateLesson: (id: number) => post<Lesson>(`/api/lessons/${id}/generate`),
    recordProgress: (id: number, correct: number, total: number, answers: AnswerResult[]) =>
      post<Lesson>(`/api/lessons/${id}/progress`, { correct, total, answers, adapted: false }),
    getLearning: () => call<LearningStats>("/api/learning"),
    listDecks: () => call<{ decks: DeckSummary[]; due: number }>("/api/cards"),
    getCardSession: (courseId: number) =>
      call<{ cards: Flashcard[] }>(`/api/courses/${courseId}/cards/session`),
    reviewCard: (id: number, grade: CardGrade) => post<CardReview>(`/api/cards/${id}/review`, { grade }),
  };
}

export type Api = ReturnType<typeof makeApi>;

/** Connexion (MOB-02) : renvoie le jeton de session à garder sur le téléphone. */
export function login(server: string, email: string, password: string, fetchImpl: typeof fetch = fetch) {
  return request<{ token: string; user: User }>(
    { server, token: null },
    "/api/auth/token",
    { method: "POST", body: JSON.stringify({ email, password }) },
    undefined,
    fetchImpl,
  );
}
