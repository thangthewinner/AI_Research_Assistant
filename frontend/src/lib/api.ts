const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_TIMEOUT = 30000;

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
  attachments?: File[];
  signal?: AbortSignal;
}

async function apiFetch(path: string, options?: RequestInit) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), API_TIMEOUT);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: controller.signal,
    });
    if (!res.ok) {
      const text = await res.text().catch(() => "Unknown error");
      throw new Error(`API ${res.status}: ${text}`);
    }
    return res;
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function fetchProjects() {
  const res = await apiFetch("/api/projects");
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

export async function* streamChat({
  agentKey,
  message,
  projectUuid,
  attachments = [],
  signal,
}: ChatStreamParams) {
  const body = new FormData();
  body.append("agent_key", agentKey);
  body.append("message", message);
  if (projectUuid) {
    body.append("project_uuid", projectUuid);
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

      buffer += decoder.decode(value, { stream: true });

      while (buffer.includes("\n")) {
        const lineEnd = buffer.indexOf("\n");
        const line = buffer.slice(0, lineEnd);
        buffer = buffer.slice(lineEnd + 1);

        if (line.startsWith("event:")) {
          const eventType = line.slice(6).trim();
          let dataLine = "";
          while (buffer.startsWith("data:")) {
            const dataLineEnd = buffer.indexOf("\n");
            if (dataLineEnd === -1) {
              dataLine = buffer.slice(5);
              buffer = "";
              break;
            }
            dataLine = buffer.slice(5, dataLineEnd);
            buffer = buffer.slice(dataLineEnd + 1);
            break;
          }
          if (dataLine) {
            try {
              yield { eventType, data: JSON.parse(dataLine) } as { eventType: string; data: Record<string, unknown> };
            } catch {
              // Malformed JSON, skip
            }
          }
        }
      }
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}
