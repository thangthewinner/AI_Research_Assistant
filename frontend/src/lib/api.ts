import type { RuntimeLogEntry } from "@/components/workspace/model";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const API_TIMEOUT = 30000;

export const API_ORIGIN = API_BASE;

export interface ChatAttachment {
  id?: string;
  name: string;
  content_type?: string;
  size_bytes?: number;
  path?: string;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  attachments?: ChatAttachment[];
}

export interface ProjectDetail {
  messages?: ChatMessage[];
}

export interface ChatStreamParams {
  agentKey: string;
  message: string;
  projectUuid: string | null;
  sessionId?: string;
  attachments?: File[];
  signal?: AbortSignal;
}

export type StreamEventData =
  | RuntimeLogEntry
  | { type: "result"; text: string; timestamp?: string; agent?: string; step?: string; metadata?: Record<string, unknown> }
  | { type: "project_created"; uuid: string; name: string }
  | { type: "step_start" | "step_complete"; step_name: string; step_number: number; total_steps: number }
  | { type: "step_error"; step_name: string; step_number: number; total_steps: number; error: string }
  | { type: "cost"; data: Record<string, unknown> }
  | { type: "pipeline"; data: Record<string, unknown> };

export interface ChatStreamEvent {
  eventType: string;
  data: StreamEventData;
}

function withTimeoutSignal(signal?: AbortSignal | null) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), API_TIMEOUT);

  if (!signal) {
    return { signal: controller.signal, cleanup: () => clearTimeout(timeoutId) };
  }

  if (signal.aborted) {
    controller.abort(signal.reason);
    return { signal: controller.signal, cleanup: () => clearTimeout(timeoutId) };
  }

  const abortFromCaller = () => controller.abort(signal.reason);
  signal.addEventListener("abort", abortFromCaller, { once: true });

  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timeoutId);
      signal.removeEventListener("abort", abortFromCaller);
    },
  };
}

async function apiFetch(path: string, options?: RequestInit) {
  const { signal, cleanup } = withTimeoutSignal(options?.signal);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal,
    });
    if (!res.ok) {
      const text = await res.text().catch(() => "Unknown error");
      throw new Error(`API ${res.status}: ${text}`);
    }
    return res;
  } finally {
    cleanup();
  }
}

export async function fetchProjects(options?: RequestInit) {
  const res = await apiFetch("/api/projects", options);
  return res.json();
}

export async function createProject(name: string, topic: string) {
  const res = await apiFetch("/api/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, topic }),
  });
  return res.json();
}

export async function deleteProject(uuid: string) {
  const res = await apiFetch(`/api/projects/${uuid}`, { method: "DELETE" });
  return res.json();
}

export async function fetchProject(uuid: string): Promise<ProjectDetail> {
  const res = await apiFetch(`/api/projects/${uuid}`);
  return res.json();
}

export async function fetchFiles(uuid: string) {
  const res = await apiFetch(`/api/projects/${uuid}/files`);
  return res.json();
}

export async function fetchFile(uuid: string, path: string) {
  const encoded = encodeURIComponent(path);
  const res = await apiFetch(`/api/projects/${uuid}/files/${encoded}`);
  return res.json();
}

export async function uploadFile(uuid: string, file: File, directory = "user_data") {
  const body = new FormData();
  body.append("file", file);
  body.append("directory", directory);

  const res = await apiFetch(`/api/projects/${uuid}/files/upload`, {
    method: "POST",
    body,
  });
  return res.json();
}

export function fileAssetUrl(uuid: string, path: string) {
  const encoded = path.split("/").map(encodeURIComponent).join("/");
  return `${API_BASE}/api/projects/${uuid}/files/${encoded}/content`;
}

export async function deleteFile(uuid: string, path: string) {
  const encoded = encodeURIComponent(path);
  const res = await apiFetch(`/api/projects/${uuid}/files/${encoded}`, {
    method: "DELETE",
  });
  return res.json();
}

export async function fetchSettings() {
  const res = await apiFetch("/api/settings");
  return res.json();
}

export async function updateSettings(settings: Record<string, unknown>) {
  const res = await apiFetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });
  return res.json();
}

export interface RuntimeEventRecord {
  project_uuid: string;
  session_id: string;
  run_id: string;
  trace_id: string;
  timestamp: string;
  event_type: string;
  agent_name: string;
  status: string;
  metadata: Record<string, unknown>;
}

export async function fetchProjectRuntimeEvents(
  uuid: string,
  sessionId?: string
): Promise<{ events: RuntimeEventRecord[] }> {
  const query = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : "";
  const res = await apiFetch(`/api/projects/${uuid}/runtime-events${query}`);
  return res.json();
}

function parseSseFrame(frame: string): ChatStreamEvent | null {
  let eventType = "message";
  const dataLines: string[] = [];

  for (const rawLine of frame.split("\n")) {
    if (!rawLine || rawLine.startsWith(":")) {
      continue;
    }

    if (rawLine.startsWith("event:")) {
      eventType = rawLine.slice(6).trim() || "message";
      continue;
    }

    if (rawLine.startsWith("data:")) {
      dataLines.push(rawLine.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) {
    return null;
  }

  try {
    return {
      eventType,
      data: JSON.parse(dataLines.join("\n")),
    } as ChatStreamEvent;
  } catch {
    return null;
  }
}

export async function* streamChat({
  agentKey,
  message,
  projectUuid,
  sessionId,
  attachments = [],
  signal,
}: ChatStreamParams) {
  const body = new FormData();
  body.append("agent_key", agentKey);
  body.append("message", message);
  if (projectUuid) {
    body.append("project_uuid", projectUuid);
  }
  if (sessionId) {
    body.append("session_id", sessionId);
  }
  for (const attachment of attachments) {
    body.append("attachments", attachment);
  }

  const response = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    body,
    signal,
  });

  if (!response.ok || !response.body) {
    throw new Error(`Chat failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n?|\n/g, "\n");

      while (buffer.includes("\n\n")) {
        const frameEnd = buffer.indexOf("\n\n");
        const frame = buffer.slice(0, frameEnd);
        buffer = buffer.slice(frameEnd + 2);

        const parsed = parseSseFrame(frame);
        if (parsed) {
          yield parsed;
        }
      }
    }

    const parsed = parseSseFrame(buffer);
    if (parsed) {
      yield parsed;
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}
