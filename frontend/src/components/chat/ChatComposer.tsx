"use client";

import { useEffect, useRef, useState } from "react";
import { AtSign, Paperclip, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PendingAttachmentList } from "./PendingAttachmentList";

const AGENTS = [
  { key: "deep-survey", label: "Deep Survey", desc: "Literature search & synthesis" },
  { key: "idea-spark", label: "Idea Spark", desc: "Generate & score research ideas" },
  { key: "method-design", label: "Method Design", desc: "Design architecture & algorithm" },
  { key: "auto-experiment", label: "Auto Experiment", desc: "Generate, validate & run code" },
  { key: "data-analysis", label: "Data Analysis", desc: "EDA & statistical analysis" },
  { key: "reproduce-paper", label: "Reproduce Paper", desc: "Reproduce arXiv papers" },
  { key: "paper-writing", label: "Paper Writing", desc: "Write LaTeX & compile PDF" },
];

const ACCEPTED_EXTENSIONS = new Set([
  "pdf",
  "txt",
  "md",
  "docx",
  "png",
  "jpg",
  "jpeg",
  "gif",
  "webp",
  "svg",
  "csv",
  "xlsx",
]);
const MAX_ATTACHMENTS = 5;
const MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024;

function isSupportedFile(file: File) {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  return ACCEPTED_EXTENSIONS.has(ext);
}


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

interface SendPayload {
  text: string;
  agentKey: string;
  attachments: File[];
}

interface ChatComposerProps {
  streaming: boolean;
  pendingAttachments: File[];
  onPendingAttachmentsChange: (attachments: File[]) => void;
  onSend: (payload: SendPayload) => Promise<void>;
}

export function ChatComposer({
  streaming,
  pendingAttachments,
  onPendingAttachmentsChange,
  onSend,
}: ChatComposerProps) {
  const [showMention, setShowMention] = useState(false);
  const [mentionQuery, setMentionQuery] = useState("");
  const [mentionIndex, setMentionIndex] = useState(0);
  const [draftText, setDraftText] = useState("");
  const [activeAgents, setActiveAgents] = useState<string[]>([]);
  const editorRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const mentionRangeRef = useRef<Range | null>(null);

  const syncEditorState = (root: HTMLDivElement | null) => {
    if (!root) {
      setDraftText("");
      setActiveAgents([]);
      return;
    }
    setDraftText(getTextContent(root));
    setActiveAgents(getAgentKeys(root));
  };

  useEffect(() => {
    if (!showMention) return;
    const handleClickOutside = (e: MouseEvent) => {
      const editor = editorRef.current;
      if (!editor) return;
      const dropdown = editor.parentElement?.querySelector("[data-mention-dropdown]");
      if (!editor.contains(e.target as Node) && !(dropdown && dropdown.contains(e.target as Node))) {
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

    if (!textBefore.startsWith("@")) {
      setShowMention(false);
      mentionRangeRef.current = null;
      return;
    }

    const query = textBefore.slice(1);
    const node = range.endContainer;
    if (node.nodeType === Node.TEXT_NODE && !query.includes(" ") && !query.includes("\n")) {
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
      return document.contains(range.commonAncestorContainer);
    } catch {
      return false;
    }
  };

  const adjustHeight = () => {
    const editor = editorRef.current;
    if (!editor) return;
    editor.style.height = "auto";
    const newHeight = Math.min(Math.max(editor.scrollHeight, 40), 200);
    editor.style.height = `${newHeight}px`;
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

    const space = document.createTextNode(" ");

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
    syncEditorState(editor);
    editor.focus();
  };

  const handleSend = async () => {
    if (streaming) return;
    const editor = editorRef.current;
    if (!editor) return;

    const text = draftText;
    if (!text.trim() && pendingAttachments.length === 0) return;

    const agentKey = activeAgents.length > 0 ? `@${activeAgents[0]}` : "";
    const attachments = [...pendingAttachments];

    try {
      await onSend({ text, agentKey, attachments });
    } catch {
      return;
    }

    editor.innerHTML = "";
    syncEditorState(editor);
    adjustHeight();
    onPendingAttachmentsChange([]);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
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
      void handleSend();
    }
  };

  const handleInput = () => {
    const editor = editorRef.current;
    syncEditorState(editor);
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
    syncEditorState(editorRef.current);
    checkMention();
    adjustHeight();
  };

  const appendMentionTrigger = () => {
    const editor = editorRef.current;
    if (!editor) return;

    editor.focus();
    const sel = window.getSelection();
    let range: Range | null = null;

    if (sel && sel.rangeCount > 0) {
      const currentRange = sel.getRangeAt(0);
      if (editor.contains(currentRange.commonAncestorContainer)) {
        range = currentRange;
      }
    }

    if (!range) {
      range = document.createRange();
      range.selectNodeContents(editor);
      range.collapse(false);
      sel?.removeAllRanges();
      if (sel) {
        sel.addRange(range);
      }
    }

    const textNode = document.createTextNode("@");
    range.insertNode(textNode);
    range.setStartAfter(textNode);
    range.setEndAfter(textNode);

    if (sel) {
      sel.removeAllRanges();
      sel.addRange(range);
    }

    const atRange = document.createRange();
    atRange.setStart(textNode, 0);
    atRange.setEnd(textNode, 1);
    mentionRangeRef.current = atRange;
    setMentionQuery("");
    setMentionIndex(0);
    setShowMention(true);

    syncEditorState(editor);
    adjustHeight();
  };

  const handleAttachmentInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    if (files.length === 0) return;

    const accepted = [...pendingAttachments];
    for (const file of files) {
      if (accepted.length >= MAX_ATTACHMENTS) break;
      if (!isSupportedFile(file)) continue;
      if (file.size > MAX_ATTACHMENT_BYTES) continue;
      accepted.push(file);
    }

    onPendingAttachmentsChange(accepted);
    e.target.value = "";
  };

  const removePendingAttachment = (index: number) => {
    onPendingAttachmentsChange(pendingAttachments.filter((_, currentIndex) => currentIndex !== index));
  };

  return (
    <div className="border-t border-slate-200 p-3 flex flex-col gap-2 relative">
      <PendingAttachmentList attachments={pendingAttachments} onRemove={removePendingAttachment} />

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
            data-placeholder="Ask anything…"
            style={{ whiteSpace: "pre-wrap" }}
          />

          {showMention && filteredAgents.length > 0 && (
            <div
              data-mention-dropdown
              className="absolute left-0 right-0 bottom-full mb-1 bg-white border border-slate-200 rounded-md shadow-lg max-h-48 overflow-y-auto z-50"
            >
              {filteredAgents.map((a, index) => (
                <button
                  key={a.key}
                  onClick={() => insertMention(a.key)}
                  className={`w-full text-left px-3 py-2 text-sm flex flex-col ${
                    index === mentionIndex ? "bg-indigo-50" : "hover:bg-slate-50"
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
          onClick={() => void handleSend()}
          disabled={streaming || (!draftText.trim() && pendingAttachments.length === 0)}
          aria-label="Send message"
        >
          <Send className="w-4 h-4" />
        </Button>
      </div>

      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={appendMentionTrigger}
          disabled={streaming}
          className="px-2 text-xs text-slate-500 hover:text-indigo-600"
          title="Mention an agent"
        >
          <AtSign className="w-4 h-4" />
          <span>Mention</span>
        </Button>
        <input
          ref={fileInputRef}
          type="file"
          multiple
          className="hidden"
          onChange={handleAttachmentInput}
          aria-label="Upload files"
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => fileInputRef.current?.click()}
          disabled={streaming}
          aria-label="Upload files"
          className="border-dashed border-slate-300 bg-slate-50 text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
        >
          <Paperclip className="w-4 h-4" />
          <span>Upload files</span>
        </Button>
      </div>

      {activeAgents.length > 0 && (
        <div className="text-xs text-indigo-600">
          Target agent: {activeAgents.map((a) => `@${a}`).join(", ")}
        </div>
      )}
    </div>
  );
}
