export interface ChatAttachment {
  name: string;
  path: string;
  previewKind: string;
  size: number;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  attachments?: ChatAttachment[];
}

export interface ChatStreamRequest {
  agentKey: string;
  message: string;
  projectUuid: string | null;
  sessionId?: string;
  attachments?: File[];
  signal?: AbortSignal;
}
