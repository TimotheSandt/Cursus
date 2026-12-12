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

export type DocumentRef = { id: number; filename: string };
export type Source = { document_id: number; filename: string; page: number | null; excerpt: string };
export type DocumentInfo = {
  id: number;
  filename: string;
  kind: string;
  size: number;
  page_count: number | null;
  chunk_count: number;
  characters: number;
  created_at: string;
};
export type ChatMessage = { role: "user" | "assistant"; content: string };
export type ChatReply = { answer: string; sources: (Source & { ref: number })[] };

export type Course = CourseSummary & {
  provider: string;
  documents: DocumentRef[];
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
  sources: Source[];
  completed: boolean;
  score_correct: number | null;
  score_total: number | null;
  previous_lesson_id: number | null;
  next_lesson_id: number | null;
};

/** Type de fournisseur d'IA qu'un compte peut configurer. */
export type ProviderKind = {
  name: string;
  label: string;
  /** "required" ou "optional" */
  secret: string;
  secret_label: string;
  /** Libellé de l'adresse à saisir ; null : adresse fixe. */
  url_label: string | null;
  default_url: string | null;
  /** Modèle proposé ("" : à saisir). */
  default_model: string;
  help_url: string | null;
  hint: string;
};
export type AIConnection = {
  kind: string;
  model: string;
  base_url: string | null;
  /** 4 derniers caractères du secret enregistré. */
  secret_hint: string | null;
  complete: boolean;
};
/** Secret absent : inchangé ; chaîne vide : supprimé. */
export type ConnectionInput = { model: string; base_url?: string | null; secret?: string };
export type AppSettings = {
  provider: string | null;
  kinds: ProviderKind[];
  connections: AIConnection[];
  can_store_keys: boolean;
};
export type ConnectionTest = { ok: boolean; message: string };
export type User = { id: number; email: string; is_admin: boolean };

/** Événement émis quand l'API répond 401 : la session a expiré ou n'existe pas. */
export const UNAUTHORIZED_EVENT = "cursus:unauthorized";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(
  path: string,
  init?: RequestInit,
  fetchImpl: typeof fetch = fetch,
  json = true,
): Promise<T> {
  let response: Response;
  try {
    response = await fetchImpl(`${API_URL}${path}`, {
      cache: "no-store",
      // Cookie de session (même origine en production, autre port en développement).
      credentials: "include",
      ...init,
      headers: json ? { "Content-Type": "application/json", ...init?.headers } : init?.headers,
    });
  } catch {
    throw new ApiError(0, "L'API est injoignable. Le backend est-il lancé ?");
  }
  if (response.status === 401 && !path.startsWith("/api/auth/") && typeof window !== "undefined") {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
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
  createCourse: (topic: string, level: Level, documentIds: number[] = []) =>
    request<Course>("/api/courses", {
      method: "POST",
      body: JSON.stringify({ topic, level, document_ids: documentIds }),
    }),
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
  listDocuments: () => request<DocumentInfo[]>("/api/documents"),
  uploadDocument: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    // Pas de Content-Type JSON : le navigateur pose lui-même l'en-tête multipart.
    return request<DocumentInfo>("/api/documents", { method: "POST", body: form, headers: {} }, fetch, false);
  },
  deleteDocument: (id: number) => request<void>(`/api/documents/${id}`, { method: "DELETE" }),
  chat: (messages: ChatMessage[], context: { lessonId?: number; courseId?: number }) =>
    request<ChatReply>("/api/chat", {
      method: "POST",
      body: JSON.stringify({ messages, lesson_id: context.lessonId, course_id: context.courseId }),
    }),
  getSettings: () => request<AppSettings>("/api/settings"),
  updateSettings: (provider: string) =>
    request<AppSettings>("/api/settings", { method: "PUT", body: JSON.stringify({ provider }) }),
  saveConnection: (kind: string, input: ConnectionInput) =>
    request<AppSettings>(`/api/settings/connections/${encodeURIComponent(kind)}`, {
      method: "PUT",
      body: JSON.stringify(input),
    }),
  deleteConnection: (kind: string) =>
    request<AppSettings>(`/api/settings/connections/${encodeURIComponent(kind)}`, {
      method: "DELETE",
    }),
  testConnection: (kind: string) =>
    request<ConnectionTest>(`/api/settings/connections/${encodeURIComponent(kind)}/test`, {
      method: "POST",
    }),
  me: () => request<User>("/api/auth/me"),
  login: (email: string, password: string) =>
    request<User>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string) =>
    request<User>("/api/auth/register", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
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
