"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Send, Bot, User, Loader2, Play, AtSign, ChevronDown } from "lucide-react";
import { streamChat, fetchProject } from "@/lib/api";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface Message {
  role: "user" | "assistant";
  content: string;
  mode?: "ask" | "plan" | "execute";
}

interface ChatPanelProps {
  activeProject: string | null;
  onSelectProject: (uuid: string) => void;
  onProjectCreated: () => void;
  onLog: (text: string) => void;
  onClearLogs: () => void;
}

type Mode = "ask" | "plan" | "execute";

const AGENTS = [
  { key: "deep-survey", label: "Deep Survey", desc: "Literature search & synthesis" },
  { key: "idea-spark", label: "Idea Spark", desc: "Generate & score research ideas" },
  { key: "method-design", label: "Method Design", desc: "Design architecture & algorithm" },
  { key: "auto-experiment", label: "Auto Experiment", desc: "Generate, validate & run code" },
  { key: "data-analysis", label: "Data Analysis", desc: "EDA & statistical analysis" },
  { key: "reproduce-paper", label: "Reproduce Paper", desc: "Reproduce arXiv papers" },
  { key: "paper-writing", label: "Paper Writing", desc: "Write LaTeX & compile PDF" },
];

const MODE_LABELS: Record<Mode, string> = {
  ask: "Ask",
  plan: "Plan",
  execute: "Execute",
};

function getTextContent(root: HTMLElement): string {
  let text = "";
  for (const node of root.childNodes) {
    if (node.nodeType === Node.TEXT_NODE) {
      text += node.textContent || "";
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      const el = node as HTMLElement;
      if (el.tagName === "BR") {
        text += "\n";
      } else if (el.classList.contains("agent-token")) {
        text += el.textContent || "";
      } else {
        text += getTextContent(el);
      }
    }
  }
  return text;
}

function getAgentKeys(root: HTMLElement): string[] {
  const keys: string[] = [];
  root.querySelectorAll(".agent-token").forEach((el) => {
    const key = el.getAttribute("data-agent");
    if (key) keys.push(key);
  });
  return keys;
}

function isEmpty(root: HTMLElement): boolean {
  return getTextContent(root).trim().length === 0;
}

export function ChatPanel({ activeProject, onSelectProject, onProjectCreated, onLog, onClearLogs }: ChatPanelProps) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [mode, setMode] = useState<Mode>("ask");
  const [pendingPlan, setPendingPlan] = useState<{ msg: string; agent: string } | null>(null);

  const [showMention, setShowMention] = useState(false);
  const [mentionQuery, setMentionQuery] = useState("");
  const [mentionIndex, setMentionIndex] = useState(0);
  const editorRef = useRef<HTMLDivElement>(null);
  const mentionRangeRef = useRef<Range | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const loadHistory = useCallback(async () => {
    if (!activeProject) {
      setMessages([]);
      return;
    }
    try {
      const data = await fetchProject(activeProject);
      const history = (data.messages || []).map((m: { role: string; content: string }) => ({
        role: m.role as "user" | "assistant",
        content: m.content,
      }));
      setMessages(history);
    } catch (err) {
      console.error("Failed to load history:", err);
      setMessages([]);
    }
  }, [activeProject]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!showMention) return;
    const handleClickOutside = (e: MouseEvent) => {
      const editor = editorRef.current;
      if (!editor) return;
      const dropdown = editor.parentElement?.querySelector("[data-mention-dropdown]");
      if (
        !editor.contains(e.target as Node) &&
        !(dropdown && dropdown.contains(e.target as Node))
      ) {
        setShowMention(false);
        mentionRangeRef.current = null;
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [showMention]);

  const filteredAgents = AGENTS.filter(
    (a) =>
      a.key.toLowerCase().includes(mentionQuery.toLowerCase()) ||
      a.label.toLowerCase().includes(mentionQuery.toLowerCase())
  );

  const checkMention = () => {
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0) {
      setShowMention(false);
      return;
    }
    const range = sel.getRangeAt(0);
    if (!editorRef.current?.contains(range.commonAncestorContainer)) {
      setShowMention(false);
      return;
    }

    const preRange = range.cloneRange();
    preRange.setStart(editorRef.current, 0);
    const textBefore = preRange.toString();

    // Only allow @mention at the very beginning of the input
    if (!textBefore.startsWith("@")) {
      setShowMention(false);
      mentionRangeRef.current = null;
      return;
    }

    const query = textBefore.slice(1);
    const node = range.endContainer;
    if (
      node.nodeType === Node.TEXT_NODE &&
      !query.includes(" ") &&
      !query.includes("\n")
    ) {
      setMentionQuery(query);
      setShowMention(true);
      setMentionIndex(0);
      const atRange = document.createRange();
      atRange.setStart(editorRef.current, 0);
      atRange.setEnd(range.endContainer, range.endOffset);
      mentionRangeRef.current = atRange;
      return;
    }

    setShowMention(false);
    mentionRangeRef.current = null;
  };

  const isRangeValid = (range: Range | null): boolean => {
    if (!range) return false;
    try {
      const container = range.commonAncestorContainer;
      return document.contains(container);
    } catch {
      return false;
    }
  };

  const insertMention = (agentKey: string) => {
    const editor = editorRef.current;
    if (!editor) return;

    const sel = window.getSelection();
    if (mentionRangeRef.current && sel && isRangeValid(mentionRangeRef.current)) {
      sel.removeAllRanges();
      sel.addRange(mentionRangeRef.current);
      const range = sel.getRangeAt(0);
      range.deleteContents();
    }

    const span = document.createElement("span");
    span.className =
      "agent-token inline-block bg-indigo-100 text-indigo-700 px-1.5 py-0.5 rounded text-sm mx-0.5 select-none";
    span.contentEditable = "false";
    span.setAttribute("data-agent", agentKey);
    span.textContent = `@${agentKey}`;

    const space = document.createTextNode("\u00A0");

    if (sel && sel.rangeCount > 0) {
      const range = sel.getRangeAt(0);
      range.insertNode(space);
      range.insertNode(span);
      range.setStartAfter(space);
      range.setEndAfter(space);
      sel.removeAllRanges();
      sel.addRange(range);
    } else {
      editor.appendChild(span);
      editor.appendChild(space);
    }

    setShowMention(false);
    mentionRangeRef.current = null;
    adjustHeight();
    editor.focus();
  };

  const adjustHeight = () => {
    const editor = editorRef.current;
    if (!editor) return;
    editor.style.height = "auto";
    const newHeight = Math.min(Math.max(editor.scrollHeight, 40), 200);
    editor.style.height = `${newHeight}px`;
  };

  const doSend = async (msg: string, sendMode: Mode, sendAgent: string) => {
    if (!msg.trim()) return;

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    onClearLogs();

    setStreaming(true);
    let assistantContent = "";
    setMessages((prev) => [...prev, { role: "assistant", content: "", mode: sendMode }]);

    try {
      for await (const { eventType, data } of streamChat(sendAgent, msg, activeProject, sendMode, controller.signal)) {
        if (eventType === "project") {
          if ((data as { uuid?: string }).uuid) {
            onSelectProject((data as { uuid: string }).uuid);
            onProjectCreated();
          }
          continue;
        }

        if (eventType === "log" && (data as { type?: string; text?: string }).type === "log") {
          onLog((data as { text: string }).text);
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
            mode: sendMode,
          };
          return copy;
        });
      }
    } catch (err) {
      if ((err as Error).name === "AbortError") {
        assistantContent += "\n[Cancelled]";
      } else {
        console.error("Streaming error:", err);
        assistantContent += "\n✗ Error: " + (err as Error).message;
      }
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1] = {
          role: "assistant",
          content: assistantContent,
          mode: sendMode,
        };
        return copy;
      });
    } finally {
      setStreaming(false);
      abortControllerRef.current = null;
    }
  };

  const handleSend = async () => {
    if (streaming) return;
    const editor = editorRef.current;
    if (!editor || isEmpty(editor)) return;

    const text = getTextContent(editor);
    const agents = getAgentKeys(editor);
    const sendAgent = agents.length > 0 ? `@${agents[0]}` : "";
    const userDisplay = text;

    editor.innerHTML = "";
    adjustHeight();

    setMessages((prev) => [...prev, { role: "user", content: userDisplay }]);

    if (mode === "plan") {
      setPendingPlan({ msg: text, agent: sendAgent });
    }

    await doSend(text, mode, sendAgent);
  };

  const handleExecutePlan = async () => {
    if (!pendingPlan || streaming) return;
    setPendingPlan(null);
    setMessages((prev) => [
      ...prev,
      { role: "user", content: `Execute plan: ${pendingPlan.msg}` },
    ]);
    await doSend(pendingPlan.msg, "execute", pendingPlan.agent);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (showMention) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setMentionIndex((i) => (i + 1) % filteredAgents.length);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setMentionIndex((i) => (i - 1 + filteredAgents.length) % filteredAgents.length);
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        if (filteredAgents[mentionIndex]) {
          insertMention(filteredAgents[mentionIndex].key);
        }
        return;
      }
      if (e.key === "Escape") {
        setShowMention(false);
        return;
      }
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
      return;
    }
  };

  const handleInput = () => {
    checkMention();
    adjustHeight();
  };

  const handlePaste = (e: React.ClipboardEvent<HTMLDivElement>) => {
    e.preventDefault();
    const text = e.clipboardData.getData("text/plain");
    const sel = window.getSelection();
    if (sel && sel.rangeCount > 0) {
      const range = sel.getRangeAt(0);
      range.deleteContents();
      const node = document.createTextNode(text);
      range.insertNode(node);
      range.setStartAfter(node);
      range.setEndAfter(node);
      sel.removeAllRanges();
      sel.addRange(range);
    }
  };

  const activeAgents = editorRef.current ? getAgentKeys(editorRef.current) : [];
  const lastMessage = messages[messages.length - 1];
  const showExecuteButton =
    !streaming &&
    pendingPlan &&
    lastMessage?.role === "assistant" &&
    lastMessage?.mode === "plan";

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
          {messages.map((m, i) => (
            <div
              key={i}
              className={`flex gap-3 ${m.role === "user" ? "justify-end" : ""}`}
            >
              {m.role === "assistant" && (
                <Bot className="w-5 h-5 mt-1 text-indigo-600 shrink-0" />
              )}
              <div
                className={`max-w-[80%] p-3 rounded-lg text-sm ${
                  m.role === "user"
                    ? "bg-indigo-600 text-white"
                    : "bg-slate-100 text-slate-800"
                }`}
              >
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {m.content || "…"}
                </ReactMarkdown>
              </div>
              {m.role === "user" && (
                <User className="w-5 h-5 mt-1 text-slate-500 shrink-0" />
              )}
            </div>
          ))}
          {showExecuteButton && (
            <div className="flex justify-start pl-8">
              <Button
                size="sm"
                onClick={handleExecutePlan}
                className="bg-emerald-600 hover:bg-emerald-700 text-white"
              >
                <Play className="w-4 h-4 mr-1" />
                Execute Plan
              </Button>
            </div>
          )}
          {streaming && (
            <div className="flex gap-2 items-center text-slate-400 text-sm">
              <Loader2 className="w-4 h-4 animate-spin" />
              Agent is thinking…
            </div>
          )}
          <div ref={scrollRef} />
        </div>
      </ScrollArea>

      <div className="border-t border-slate-200 p-3 flex flex-col gap-2 relative">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <div
              ref={editorRef}
              contentEditable
              suppressContentEditableWarning
              onInput={handleInput}
              onKeyDown={handleKeyDown}
              onPaste={handlePaste}
              className="w-full min-h-[40px] max-h-[200px] overflow-y-auto rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 empty:before:text-slate-400 empty:before:content-[attr(data-placeholder)]"
              data-placeholder={
                mode === "ask"
                  ? "Ask anything…"
                  : mode === "plan"
                  ? "Describe what you want to plan…"
                  : "Describe the task to execute…"
              }
              style={{ whiteSpace: "pre-wrap" }}
            />

            {showMention && filteredAgents.length > 0 && (
              <div data-mention-dropdown className="absolute left-0 right-0 bottom-full mb-1 bg-white border border-slate-200 rounded-md shadow-lg max-h-48 overflow-y-auto z-50">
                {filteredAgents.map((a, i) => (
                  <button
                    key={a.key}
                    onClick={() => insertMention(a.key)}
                    className={`w-full text-left px-3 py-2 text-sm flex flex-col ${
                      i === mentionIndex ? "bg-indigo-50" : "hover:bg-slate-50"
                    }`}
                  >
                    <span className="font-medium">@{a.key}</span>
                    <span className="text-xs text-slate-500">{a.desc}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <Button
            className="self-end"
            onClick={handleSend}
            disabled={streaming || (editorRef.current ? isEmpty(editorRef.current) : true)}
          >
            <Send className="w-4 h-4" />
          </Button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              const editor = editorRef.current;
              if (!editor) return;
              editor.focus();
              const sel = window.getSelection();
              if (sel && sel.rangeCount > 0) {
                const range = sel.getRangeAt(0);
                if (editor.contains(range.commonAncestorContainer)) {
                  const textNode = document.createTextNode("@");
                  range.insertNode(textNode);
                  range.setStartAfter(textNode);
                  range.setEndAfter(textNode);
                  sel.removeAllRanges();
                  sel.addRange(range);
                } else {
                  const lastChild = editor.lastChild;
                  if (lastChild) {
                    const textNode = document.createTextNode("@");
                    editor.appendChild(textNode);
                    range.selectNodeContents(textNode);
                    range.collapse(false);
                    sel.removeAllRanges();
                    sel.addRange(range);
                  } else {
                    editor.textContent = "@";
                    range.selectNodeContents(editor);
                    range.collapse(false);
                    sel.removeAllRanges();
                    sel.addRange(range);
                  }
                }
              }
              checkMention();
            }}
            disabled={streaming}
            className="flex items-center gap-1 text-xs text-slate-500 hover:text-indigo-600 disabled:opacity-30 px-2 py-1 rounded hover:bg-slate-50 transition-colors"
            title="Mention an agent"
          >
            <AtSign className="w-4 h-4" />
            <span>Mention</span>
          </button>

          <div className="relative">
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as Mode)}
              disabled={streaming}
              className="appearance-none bg-white border border-slate-200 rounded px-2 py-1 pr-6 text-xs text-slate-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 cursor-pointer"
            >
              {(Object.keys(MODE_LABELS) as Mode[]).map((m) => (
                <option key={m} value={m}>
                  {MODE_LABELS[m]}
                </option>
              ))}
            </select>
            <ChevronDown className="w-3 h-3 absolute right-1.5 top-1/2 -translate-y-1/2 pointer-events-none text-slate-400" />
          </div>
        </div>

        {activeAgents.length > 0 && (
          <div className="text-xs text-indigo-600">
            Target agent: {activeAgents.map((a) => `@${a}`).join(", ")}
          </div>
        )}
      </div>
    </div>
  );
}
