import type {
  AuthResponse,
  ChatAskRequest,
  ChatAskResponse,
  ChatMessage,
  ChatSession,
  DocumentItem,
  MeResponse,
  StreamCitationsEvent,
  StreamDoneEvent,
  StreamErrorEvent,
  StreamTokenEvent,
} from "../types/api";

export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || "http://localhost:8001"
).replace(/\/$/, "");

export const TOKEN_STORAGE_KEY = "enterprise_rag_jwt";

export function getStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string): void {
  try {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage failures in restricted browsing modes.
  }
}

export function clearStoredToken(): void {
  try {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage failures in restricted browsing modes.
  }
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function extractErrorDetail(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as {
      detail?: string | Array<{ msg?: string; loc?: unknown[] }>;
      message?: string;
    };
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail
        .map((item) => item.msg || "Validation error")
        .join("; ");
    }
    if (typeof data.message === "string" && data.message.trim()) {
      return data.message;
    }
  } catch {
    // Response was not JSON.
  }
  return response.statusText || `Request failed with status ${response.status}`;
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    const detail = await extractErrorDetail(response);
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export async function registerUser(payload: {
  email: string;
  password: string;
  full_name: string;
  org_name: string;
}): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function loginUser(payload: {
  email: string;
  password: string;
}): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getMe(token: string): Promise<MeResponse> {
  return apiRequest<MeResponse>("/api/auth/me", { method: "GET" }, token);
}

export async function listDocuments(token: string): Promise<DocumentItem[]> {
  const data = await apiRequest<{ documents?: DocumentItem[] } | DocumentItem[]>(
    "/api/documents",
    { method: "GET" },
    token
  );
  return Array.isArray(data) ? data : data.documents ?? [];
}

export async function uploadDocument(
  token: string,
  file: File
): Promise<DocumentItem> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<DocumentItem>(
    "/api/documents/upload",
    {
      method: "POST",
      body: formData,
    },
    token
  );
}

export async function deleteDocument(
  token: string,
  docId: string
): Promise<void> {
  await apiRequest<unknown>(
    `/api/documents/${encodeURIComponent(docId)}`,
    { method: "DELETE" },
    token
  );
}

export async function listChatSessions(token: string): Promise<ChatSession[]> {
  const data = await apiRequest<{ sessions?: ChatSession[] } | ChatSession[]>(
    "/api/chat/sessions",
    { method: "GET" },
    token
  );
  return Array.isArray(data) ? data : data.sessions ?? [];
}

export async function getSessionMessages(
  token: string,
  sessionId: string
): Promise<{ session?: ChatSession; messages: ChatMessage[] }> {
  const data = await apiRequest<
    { session?: ChatSession; messages?: ChatMessage[] } | ChatMessage[]
  >(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}/messages`,
    { method: "GET" },
    token
  );
  if (Array.isArray(data)) {
    return { messages: data };
  }
  return {
    session: data.session,
    messages: data.messages ?? [],
  };
}

export async function deleteChatSession(
  token: string,
  sessionId: string
): Promise<void> {
  await apiRequest<unknown>(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
    token
  );
}

export async function askChat(
  token: string,
  payload: ChatAskRequest,
  signal?: AbortSignal
): Promise<ChatAskResponse> {
  return apiRequest<ChatAskResponse>(
    "/api/chat/ask",
    {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    },
    token
  );
}

export interface StreamChatHandlers {
  onCitations: (event: StreamCitationsEvent) => void;
  onToken: (event: StreamTokenEvent) => void;
  onDone: (event: StreamDoneEvent) => void;
  onError?: (detail: string) => void;
}

function parseSseFrame(
  rawFrame: string,
  handlers: StreamChatHandlers,
  state: { receivedAnyToken: boolean; receivedDone: boolean }
): void {
  const trimmed = rawFrame.trim();
  if (!trimmed) {
    return;
  }

  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of trimmed.split("\n")) {
    if (line.startsWith(":")) {
      continue;
    }
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) {
    return;
  }

  const rawData = dataLines.join("\n");
  if (eventName === "citations") {
    const parsed = JSON.parse(rawData) as StreamCitationsEvent;
    handlers.onCitations(parsed);
  } else if (eventName === "token") {
    const parsed = JSON.parse(rawData) as StreamTokenEvent;
    if (parsed.text) {
      state.receivedAnyToken = true;
      handlers.onToken(parsed);
    }
  } else if (eventName === "done") {
    state.receivedDone = true;
    const parsed = JSON.parse(rawData) as StreamDoneEvent;
    handlers.onDone(parsed);
  } else if (eventName === "error") {
    const parsed = JSON.parse(rawData) as StreamErrorEvent;
    throw new Error(parsed.detail || "An error occurred during streaming.");
  }
}

export async function streamChat(
  token: string,
  payload: ChatAskRequest,
  handlers: StreamChatHandlers,
  signal?: AbortSignal
): Promise<void> {
  const state = { receivedAnyToken: false, receivedDone: false };

  try {
    const response = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(payload),
      signal,
    });

    if (!response.ok) {
      const detail = await extractErrorDetail(response);
      throw new ApiError(response.status, detail);
    }

    if (!response.body) {
      throw new Error("Streaming response body is unavailable.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (value) {
        buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, "\n");
        let boundary = buffer.indexOf("\n\n");
        while (boundary !== -1) {
          const frame = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          parseSseFrame(frame, handlers, state);
          boundary = buffer.indexOf("\n\n");
        }
      }
      if (done) {
        break;
      }
    }

    if (buffer.trim()) {
      parseSseFrame(buffer, handlers, state);
    }

    if (!state.receivedDone && !signal?.aborted) {
      throw new Error("Stream ended unexpectedly before completion.");
    }
  } catch (err) {
    if (signal?.aborted || (err instanceof DOMException && err.name === "AbortError")) {
      throw err;
    }

    // Do not fall back on auth/validation/config errors where /ask would fail identically.
    if (err instanceof ApiError && [401, 403, 404, 422, 503].includes(err.status)) {
      throw err;
    }

    if (!state.receivedAnyToken) {
      const fallback = await askChat(token, payload, signal);
      handlers.onCitations({
        session_id: fallback.session_id,
        citations: fallback.citations,
        cached: fallback.cached,
      });
      handlers.onToken({ text: fallback.answer });
      handlers.onDone({
        message_id: fallback.message_id,
        latency_ms: fallback.latency_ms,
        cached: fallback.cached,
      });
      return;
    }

    const message =
      err instanceof Error ? err.message : "Failed to complete response stream.";
    handlers.onError?.(message);
    throw err;
  }
}
