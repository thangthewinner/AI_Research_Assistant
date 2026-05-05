"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Bot, Loader2, User } from "lucide-react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { fetchProject, streamChat, type ChatAttachment, type ChatMessage } from "@/lib/api";
import type { RuntimeLogEntry } from "@/components/workspace/model";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ChatComposer } from "./ChatComposer";
import { MessageAttachments } from "./MessageAttachments";

interface ChatPanelProps {
  activeProject: string | null;
  onSelectProject: (uuid: string) => void;
  onProjectCreated: () => void;
  onLog: (projectKey: string, entry: RuntimeLogEntry) => void;
  onClearLogs: (projectKey: string) => void;
  onOpenAttachment: (path: string) => void;
  onMessageSent: (sessionId: string) => void;
}

const DRAFT_PROJECT_KEY = "__draft__";

function createSessionId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `sess_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

function projectKey(projectId: string | null) {
  return projectId ?? DRAFT_PROJECT_KEY;
}

function moveProjectMessages(
  state: Record<string, ChatMessage[]>,
  fromKey: string,
  toKey: string
): Record<string, ChatMessage[]> {
  if (fromKey === toKey || !state[fromKey]) {
    return state;
  }

  const { [fromKey]: messages, ...rest } = state;
  return {
    ...rest,
    [toKey]: messages,
  };
}

export function ChatPanel({
  activeProject,
  onSelectProject,
  onProjectCreated,
  onLog,
  onClearLogs,
  onOpenAttachment,
  onMessageSent,
}: ChatPanelProps) {
  const [messageStateByProject, setMessageStateByProject] = useState<Record<string, ChatMessage[]>>({});
  const [streamingProjectKey, setStreamingProjectKey] = useState<string | null>(null);
  const [pendingAttachmentsState, setPendingAttachmentsState] = useState<{ projectId: string | null; files: File[] }>({
    projectId: activeProject,
    files: [],
  });
  const abortControllerRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const historyRequestIdRef = useRef(0);
  const currentProjectRef = useRef<string | null>(activeProject);
  const sessionIdRef = useRef(createSessionId());

  const activeProjectKey = projectKey(activeProject);
  const activeMessages = useMemo(() => messageStateByProject[activeProjectKey] ?? [], [messageStateByProject, activeProjectKey]);
  const streaming = streamingProjectKey === activeProjectKey;

  const updateProjectMessages = useCallback((targetKey: string, updater: (messages: ChatMessage[]) => ChatMessage[]) => {
    setMessageStateByProject((prev) => ({
      ...prev,
      [targetKey]: updater(prev[targetKey] ?? []),
    }));
  }, []);

  useEffect(() => {
    currentProjectRef.current = activeProject;
  }, [activeProject]);

  useEffect(() => {
    abortControllerRef.current?.abort();
  }, [activeProjectKey]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    const requestId = ++historyRequestIdRef.current;

    async function loadCurrentHistory() {
      if (!activeProject) {
        return;
      }

      try {
        const data = await fetchProject(activeProject);
        if (historyRequestIdRef.current !== requestId) {
          return;
        }
        setMessageStateByProject((prev) => {
          if (prev[activeProject]?.length) {
            return prev;
          }
          return {
            ...prev,
            [activeProject]: data.messages || [],
          };
        });
      } catch (err) {
        console.error("Failed to load history:", err);
        if (historyRequestIdRef.current !== requestId) {
          return;
        }
        setMessageStateByProject((prev) => {
          if (prev[activeProject]?.length) {
            return prev;
          }
          return {
            ...prev,
            [activeProject]: [],
          };
        });
      }
    }

    void loadCurrentHistory();
  }, [activeProject]);

  useEffect(() => {
    scrollRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [activeMessages]);

  const pendingAttachments = pendingAttachmentsState.projectId === activeProject ? pendingAttachmentsState.files : [];

  const doSend = async (msg: string, sendAgent: string, attachments: File[] = []) => {
    const sendProjectKey = projectKey(currentProjectRef.current);
    let targetProjectKey = sendProjectKey;

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    onClearLogs(sendProjectKey);
    setStreamingProjectKey(sendProjectKey);

    let assistantContent = "";
    let sendError: Error | null = null;
    updateProjectMessages(sendProjectKey, (messages) => [...messages, { role: "assistant", content: "" }]);

    try {
      for await (const { eventType, data } of streamChat({
        agentKey: sendAgent,
        message: msg,
        projectUuid: currentProjectRef.current,
        sessionId: sessionIdRef.current,
        attachments,
        signal: controller.signal,
      })) {
        if (eventType === "project" && (data as { uuid?: string }).uuid) {
          const newProjectId = (data as { uuid: string }).uuid;
          const nextProjectKey = projectKey(newProjectId);
          targetProjectKey = nextProjectKey;
          currentProjectRef.current = newProjectId;
          setMessageStateByProject((prev) => moveProjectMessages(prev, sendProjectKey, nextProjectKey));
          setStreamingProjectKey(nextProjectKey);
          onSelectProject(newProjectId);
          onProjectCreated();
          continue;
        }

        if (eventType === "log" && (data as { type?: string }).type === "log") {
          onLog(targetProjectKey, data as RuntimeLogEntry);
          continue;
        }

        if (eventType === "result" && (data as { text?: string }).text) {
          assistantContent += (data as { text: string }).text;
        }

        updateProjectMessages(targetProjectKey, (messages) => {
          const copy = [...messages];
          copy[copy.length - 1] = {
            role: "assistant",
            content: assistantContent,
          };
          return copy;
        });
      }
    } catch (err) {
      const error = err as Error;
      if (error.name === "AbortError") {
        assistantContent += "\n[Cancelled]";
      } else {
        console.error("Streaming error:", err);
        assistantContent += `\n✗ Error: ${error.message}`;
        sendError = error;
      }
      updateProjectMessages(targetProjectKey, (messages) => {
        const copy = [...messages];
        copy[copy.length - 1] = {
          role: "assistant",
          content: assistantContent,
        };
        return copy;
      });
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
        setStreamingProjectKey(null);
      }
    }

    if (sendError) {
      throw sendError;
    }
  };

  const handleSend = async ({
    text,
    agentKey,
    attachments,
  }: {
    text: string;
    agentKey: string;
    attachments: File[];
  }) => {
    const sendProjectKey = activeProjectKey;

    updateProjectMessages(sendProjectKey, (messages) => [
      ...messages,
      {
        role: "user",
        content: text,
        attachments: attachments.map((attachment) => ({
          name: attachment.name,
          content_type: attachment.type,
          size_bytes: attachment.size,
        })),
      },
    ]);

    await doSend(text, agentKey, attachments);
    setPendingAttachmentsState({ projectId: activeProject, files: [] });
    onMessageSent(sessionIdRef.current);
    sessionIdRef.current = createSessionId();
  };

  const handleOpenAttachment = (attachment: ChatAttachment) => {
    if (!attachment.path) return;
    onOpenAttachment(attachment.path);
  };

  return (
    <div className="flex flex-col h-full">
      <div className="border-b border-slate-200 p-3 flex items-center">
        <h2 className="font-semibold text-sm text-slate-700">Research Chat</h2>
      </div>

      <ScrollArea className="flex-1 p-4">
        <div className="flex flex-col gap-4">
          {activeMessages.length === 0 && !activeProject && (
            <div className="text-sm text-slate-400 text-center mt-8">
              Type a message to start a new research session.
              <br />
              Use <kbd className="px-1 py-0.5 bg-slate-100 rounded text-xs">@agent-name</kbd> to tag an agent.
            </div>
          )}
          {activeMessages.map((message, index) => (
            <div key={`${activeProjectKey}-${index}`} className={`flex gap-3 ${message.role === "user" ? "justify-end" : ""}`}>
              {message.role === "assistant" && <Bot className="w-5 h-5 mt-1 text-indigo-600 shrink-0" />}
              <div className="max-w-[80%]">
                <div
                  className={`p-3 rounded-lg text-sm ${
                    message.role === "user" ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-800"
                  }`}
                >
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content || "…"}</ReactMarkdown>
                </div>
                {message.role === "user" && message.attachments && message.attachments.length > 0 && (
                  <MessageAttachments
                    attachments={message.attachments}
                    onOpen={handleOpenAttachment}
                  />
                )}
              </div>
              {message.role === "user" && <User className="w-5 h-5 mt-1 text-slate-500 shrink-0" />}
            </div>
          ))}
          {streaming && (
            <div className="flex gap-2 items-center text-slate-400 text-sm">
              <Loader2 className="w-4 h-4 animate-spin" />
              Agent is thinking…
            </div>
          )}
          <div ref={scrollRef} />
        </div>
      </ScrollArea>

      <ChatComposer
        streaming={streaming}
        pendingAttachments={pendingAttachments}
        onPendingAttachmentsChange={(files) => setPendingAttachmentsState({ projectId: activeProject, files })}
        onSend={handleSend}
      />
    </div>
  );
}
