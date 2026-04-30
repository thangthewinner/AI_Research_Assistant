"use client";

import { useMemo, useRef } from "react";

interface ResizableColumnsProps {
  chatWidth: number;
  readerWidth: number;
  workspaceWidth: number;
  onResize: (column: "chat" | "reader", nextWidth: number) => void;
  children: [React.ReactNode, React.ReactNode, React.ReactNode];
}

const MIN_CHAT = 1;
const MAX_CHAT = 2.4;
const MIN_READER = 1;
const MAX_READER = 2.4;

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value));
}

export function ResizableColumns({
  chatWidth,
  readerWidth,
  workspaceWidth,
  onResize,
  children,
}: ResizableColumnsProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const template = useMemo(
    () => `${chatWidth}fr 8px ${readerWidth}fr 8px ${workspaceWidth}fr`,
    [chatWidth, readerWidth, workspaceWidth]
  );

  const handlePointerDown = (column: "chat" | "reader") => (event: React.PointerEvent<HTMLDivElement>) => {
    const container = containerRef.current;
    if (!container) return;

    event.preventDefault();

    const rect = container.getBoundingClientRect();
    const totalWidth = chatWidth + readerWidth + workspaceWidth;

    const handleMove = (moveEvent: PointerEvent) => {
      const ratio = (moveEvent.clientX - rect.left) / rect.width;
      if (column === "chat") {
        onResize("chat", clamp(ratio * totalWidth, MIN_CHAT, MAX_CHAT));
        return;
      }

      onResize("reader", clamp(ratio * totalWidth - chatWidth, MIN_READER, MAX_READER));
    };

    const handleUp = () => {
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
    };

    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp, { once: true });
  };

  return (
    <div ref={containerRef} className="grid h-full min-h-0" style={{ gridTemplateColumns: template }}>
      {children[0]}
      <div
        role="separator"
        aria-label="Resize chat and reader"
        className="cursor-col-resize bg-slate-200 hover:bg-slate-300"
        onPointerDown={handlePointerDown("chat")}
      />
      {children[1]}
      <div
        role="separator"
        aria-label="Resize reader and workspace"
        className="cursor-col-resize bg-slate-200 hover:bg-slate-300"
        onPointerDown={handlePointerDown("reader")}
      />
      {children[2]}
    </div>
  );
}
