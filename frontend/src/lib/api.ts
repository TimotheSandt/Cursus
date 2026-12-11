import type { Block } from "./blocks";

export type Health = { status: string; database: boolean };
export type Level = "debutant" | "intermediaire" | "avance";

export const LEVEL_LABELS: Record<Level, string> = {
  debutant: "Débutant",
  intermediaire: "Intermédiaire",
  avance: "Avancé",
};

export type CourseSummary = {
  id: number;
  title: string;
  topic: string;
  level: Level;
  description: string;
  created_at: string;
  lessons_total: number;
  lessons_completed: number;
  next_lesson_id: number | null;
};

export type LessonSummary = {
  id: number;
  title: string;
  summary: string;
  generated: boolean;
  completed: boolean;
};

export type Course = CourseSummary & {
  provider: string;
  modules: { id: number; title: string; objectives: string[]; lessons: LessonSummary[] }[];
};

export type Lesson = {
  id: number;
  course_id: number;
  course_title: string;
  module_title: string;
  title: string;
  summary: string;
  blocks: Block[] | null;
  completed: boolean;
  score_correct: number | null;
  score_total: number | null;
  previous_lesson_id: number | null;
  next_lesson_id: number | null;
};

export type ProviderInfo = { name: string; label: string; configured: boolean; model: string };
export type AppSettings = { provider: string; providers: ProviderInfo[] };

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit, fetchImpl: typeof fetch = fetch): Promise<T> {
  let response: Response;
  try {
    response = await fetchImpl(`${API_URL}${path}`, {
      cache: "no-store",
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "L'API est injoignable. Le backend est-il lancé ?");
  }
  if (!response.ok) {
    let detail = `Erreur ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* corps non JSON : on garde le message générique */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  listCourses: () => request<CourseSummary[]>("/api/courses"),
  createCourse: (topic: string, level: Level) =>
    request<Course>("/api/courses", { method: "POST", body: JSON.stringify({ topic, level }) }),
  getCourse: (id: number) => request<Course>(`/api/courses/${id}`),
  deleteCourse: (id: number) => request<void>(`/api/courses/${id}`, { method: "DELETE" }),
  getLesson: (id: number) => request<Lesson>(`/api/lessons/${id}`),
  generateLesson: (id: number, force = false) =>
    request<Lesson>(`/api/lessons/${id}/generate${force ? "?force=true" : ""}`, { method: "POST" }),
  recordProgress: (id: number, correct: number, total: number) =>
    request<Lesson>(`/api/lessons/${id}/progress`, {
      method: "POST",
      body: JSON.stringify({ correct, total }),
    }),
  getSettings: () => request<AppSettings>("/api/settings"),
  updateSettings: (provider: string) =>
    request<AppSettings>("/api/settings", { method: "PUT", body: JSON.stringify({ provider }) }),
};

export { request as _requestForTests };

type HealthOptions = {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
  timeoutMs?: number;
};

/** Interroge /api/health. Renvoie null si l'API ne répond pas (erreur, HTTP != 2xx, délai dépassé). */
export async function fetchHealth({
  baseUrl = API_URL,
  fetchImpl = fetch,
  signal,
  timeoutMs = 5000,
}: HealthOptions = {}): Promise<Health | null> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  try {
    const response = await fetchImpl(`${baseUrl}/api/health`, {
      cache: "no-store",
      signal: combined,
    });
    if (!response.ok) return null;
    return (await response.json()) as Health;
  } catch {
    return null;
  }
}
