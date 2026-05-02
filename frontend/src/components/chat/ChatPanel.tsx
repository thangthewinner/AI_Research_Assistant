"use client";

import { useEffect, useRef, useState } from "react";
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
  onLog: (entry: RuntimeLogEntry) => void;
  onClearLogs: () => void;
  onOpenAttachment: (path: string) => void;
  onMessageSent: () => void;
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
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [pendingAttachmentsState, setPendingAttachmentsState] = useState<{ projectId: string | null; files: File[] }>({
    projectId: activeProject,
    files: [],
  });
  const abortControllerRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadCurrentHistory() {
      if (!activeProject) {
        if (!cancelled) {
          setMessages([]);
        }
        return;
      }

      try {
        const data = await fetchProject(activeProject);
        if (!cancelled) {
          setMessages(data.messages || []);
        }
      } catch (err) {
        console.error("Failed to load history:", err);
        if (!cancelled) {
          setMessages([]);
        }
      }
    }

    void loadCurrentHistory();

    return () => {
      cancelled = true;
    };
  }, [activeProject]);

  useEffect(() => {
    scrollRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);



  const pendingAttachments = pendingAttachmentsState.projectId === activeProject ? pendingAttachmentsState.files : [];

  const doSend = async (msg: string, sendAgent: string, attachments: File[] = []) => {

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    onClearLogs();

    setStreaming(true);
    let assistantContent = "";
    let sendError: Error | null = null;
    setMessages((prev) => [...prev, { role: "assistant", content: "" }]);

    try {
      for await (const { eventType, data } of streamChat({
        agentKey: sendAgent,
        message: msg,
        projectUuid: activeProject,
        attachments,
        signal: controller.signal,
      })) {
        if (eventType === "project") {
          if ((data as { uuid?: string }).uuid) {
            onSelectProject((data as { uuid: string }).uuid);
            onProjectCreated();
          }
          continue;
        }

        if (eventType === "log" && (data as { type?: string }).type === "log") {
          onLog(data as RuntimeLogEntry);
          continue;
        }

        if (eventType === "result" && (data as { text?: string }).text) {
          assistantContent += (data as { text: string }).text;
        }

        setMessages((prev) => {
          const copy = [...prev];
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
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1] = {
          role: "assistant",
          content: assistantContent,
        };
        return copy;
      });
    } finally {
      setStreaming(false);
      abortControllerRef.current = null;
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
    setMessages((prev) => [
      ...prev,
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
    onMessageSent();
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
          {messages.length === 0 && !activeProject && (
            <div className="text-sm text-slate-400 text-center mt-8">
              Type a message to start a new research session.
              <br />
              Use <kbd className="px-1 py-0.5 bg-slate-100 rounded text-xs">@agent-name</kbd> to tag an agent.
            </div>
          )}
          {messages.map((message, index) => (
            <div key={index} className={`flex gap-3 ${message.role === "user" ? "justify-end" : ""}`}>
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
