"use client";

import { useMemo, useRef } from "react";

interface ColumnWidths {
  chatWidth: number;
  readerWidth: number;
  workspaceWidth: number;
}

interface ResizableColumnsProps extends ColumnWidths {
  onResize: (nextWidths: ColumnWidths) => void;
  children: [React.ReactNode, React.ReactNode, React.ReactNode];
}

const DIVIDER_WIDTH = 8;
const MIN_CHAT = 1;
const MAX_CHAT = 2.4;
const MIN_READER = 1;
const MAX_READER = 2.4;
const MIN_WORKSPACE = 0.7;
const MAX_WORKSPACE = 1.4;
const KEYBOARD_STEP = 0.1;

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value));
}

function resizeChatPair(chatWidth: number, readerWidth: number, workspaceWidth: number, delta: number): ColumnWidths {
  const pairWidth = chatWidth + readerWidth;
  const nextChatWidth = clamp(chatWidth + delta, MIN_CHAT, MAX_CHAT);
  const nextReaderWidth = clamp(pairWidth - nextChatWidth, MIN_READER, MAX_READER);
  const adjustedChatWidth = pairWidth - nextReaderWidth;

  return {
    chatWidth: adjustedChatWidth,
    readerWidth: nextReaderWidth,
    workspaceWidth,
  };
}

function resizeReaderPair(chatWidth: number, readerWidth: number, workspaceWidth: number, delta: number): ColumnWidths {
  const pairWidth = readerWidth + workspaceWidth;
  const nextReaderWidth = clamp(readerWidth + delta, MIN_READER, MAX_READER);
  const nextWorkspaceWidth = clamp(pairWidth - nextReaderWidth, MIN_WORKSPACE, MAX_WORKSPACE);
  const adjustedReaderWidth = pairWidth - nextWorkspaceWidth;

  return {
    chatWidth,
    readerWidth: adjustedReaderWidth,
    workspaceWidth: nextWorkspaceWidth,
  };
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
    () => `${chatWidth}fr ${DIVIDER_WIDTH}px ${readerWidth}fr ${DIVIDER_WIDTH}px ${workspaceWidth}fr`,
    [chatWidth, readerWidth, workspaceWidth]
  );

  const handlePointerDown = (column: "chat" | "reader") => (event: React.PointerEvent<HTMLDivElement>) => {
    const container = containerRef.current;
    if (!container) return;

    event.preventDefault();

    const rect = container.getBoundingClientRect();
    const availableWidth = rect.width - DIVIDER_WIDTH * 2;
    const totalFlex = chatWidth + readerWidth + workspaceWidth;
    const pixelsPerFlex = availableWidth / totalFlex;
    const startX = event.clientX;

    const handleMove = (moveEvent: PointerEvent) => {
      const delta = (moveEvent.clientX - startX) / pixelsPerFlex;

      onResize(
        column === "chat"
          ? resizeChatPair(chatWidth, readerWidth, workspaceWidth, delta)
          : resizeReaderPair(chatWidth, readerWidth, workspaceWidth, delta)
      );
    };

    const handleUp = () => {
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
    };

    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp, { once: true });
  };

  const handleKeyDown = (column: "chat" | "reader") => (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") {
      return;
    }

    event.preventDefault();
    const delta = event.key === "ArrowRight" ? KEYBOARD_STEP : -KEYBOARD_STEP;
    onResize(
      column === "chat"
        ? resizeChatPair(chatWidth, readerWidth, workspaceWidth, delta)
        : resizeReaderPair(chatWidth, readerWidth, workspaceWidth, delta)
    );
  };

  return (
    <div ref={containerRef} className="grid h-full min-h-0" style={{ gridTemplateColumns: template }}>
      {children[0]}
      <div
        role="separator"
        tabIndex={0}
        aria-label="Resize chat and reader"
        aria-orientation="vertical"
        className="cursor-col-resize bg-slate-200 hover:bg-slate-300 focus:bg-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        onPointerDown={handlePointerDown("chat")}
        onKeyDown={handleKeyDown("chat")}
      />
      {children[1]}
      <div
        role="separator"
        tabIndex={0}
        aria-label="Resize reader and workspace"
        aria-orientation="vertical"
        className="cursor-col-resize bg-slate-200 hover:bg-slate-300 focus:bg-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        onPointerDown={handlePointerDown("reader")}
        onKeyDown={handleKeyDown("reader")}
      />
      {children[2]}
    </div>
  );
}
