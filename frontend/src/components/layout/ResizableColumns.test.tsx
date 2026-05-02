import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ResizableColumns } from "./ResizableColumns";

class TestPointerEvent extends MouseEvent {
  pointerId: number;

  constructor(type: string, params: MouseEventInit & { pointerId?: number } = {}) {
    super(type, params);
    this.pointerId = params.pointerId ?? 0;
  }
}

const GRID_LEFT = 100;
const GRID_WIDTH = 600;
const SEPARATOR_WIDTH = 8;
const CHAT_WIDTH = 1.2;
const READER_WIDTH = 1.1;
const WORKSPACE_WIDTH = 0.9;

function mockGridRect(grid: HTMLDivElement) {
  Object.defineProperty(grid, "getBoundingClientRect", {
    configurable: true,
    value: () => ({
      left: GRID_LEFT,
      top: 0,
      width: GRID_WIDTH,
      height: 400,
      right: GRID_LEFT + GRID_WIDTH,
      bottom: 400,
      x: GRID_LEFT,
      y: 0,
      toJSON: () => ({}),
    }),
  });
}

function getDividerCenterX(column: "chat" | "reader") {
  const totalFlex = CHAT_WIDTH + READER_WIDTH + WORKSPACE_WIDTH;
  const availableWidth = GRID_WIDTH - SEPARATOR_WIDTH * 2;
  const chatPixels = (availableWidth * CHAT_WIDTH) / totalFlex;
  const readerPixels = (availableWidth * READER_WIDTH) / totalFlex;

  if (column === "chat") {
    return GRID_LEFT + chatPixels + SEPARATOR_WIDTH / 2;
  }

  return GRID_LEFT + chatPixels + SEPARATOR_WIDTH + readerPixels + SEPARATOR_WIDTH / 2;
}

describe("ResizableColumns", () => {
  it("keeps the reader and workspace widths stable when the reader divider does not move", () => {
    Object.defineProperty(window, "PointerEvent", {
      configurable: true,
      writable: true,
      value: TestPointerEvent,
    });

    const onResize = vi.fn();
    const { container } = render(
      <ResizableColumns chatWidth={CHAT_WIDTH} readerWidth={READER_WIDTH} workspaceWidth={WORKSPACE_WIDTH} onResize={onResize}>
        <div>Chat</div>
        <div>Reader</div>
        <div>Workspace</div>
      </ResizableColumns>
    );

    const grid = container.firstChild;
    if (!(grid instanceof HTMLDivElement)) {
      throw new Error("Expected grid container");
    }

    mockGridRect(grid);

    const divider = screen.getByRole("separator", { name: "Resize reader and workspace" });
    const startX = getDividerCenterX("reader");

    fireEvent.pointerDown(divider, { clientX: startX, pointerId: 1 });
    fireEvent.pointerMove(window, { clientX: startX, pointerId: 1 });
    fireEvent.pointerUp(window, { pointerId: 1 });

    expect(onResize).toHaveBeenCalledTimes(1);
    expect(onResize).toHaveBeenCalledWith({
      chatWidth: expect.closeTo(CHAT_WIDTH, 10),
      readerWidth: expect.closeTo(READER_WIDTH, 10),
      workspaceWidth: expect.closeTo(WORKSPACE_WIDTH, 10),
    });
  });

  it("redistributes width between the reader and workspace columns when dragging their divider", () => {
    Object.defineProperty(window, "PointerEvent", {
      configurable: true,
      writable: true,
      value: TestPointerEvent,
    });

    const onResize = vi.fn();
    const { container } = render(
      <ResizableColumns chatWidth={CHAT_WIDTH} readerWidth={READER_WIDTH} workspaceWidth={WORKSPACE_WIDTH} onResize={onResize}>
        <div>Chat</div>
        <div>Reader</div>
        <div>Workspace</div>
      </ResizableColumns>
    );

    const grid = container.firstChild;
    if (!(grid instanceof HTMLDivElement)) {
      throw new Error("Expected grid container");
    }

    mockGridRect(grid);

    const divider = screen.getByRole("separator", { name: "Resize reader and workspace" });
    const startX = getDividerCenterX("reader");

    fireEvent.pointerDown(divider, { clientX: startX, pointerId: 1 });
    fireEvent.pointerMove(window, { clientX: startX + 20, pointerId: 1 });
    fireEvent.pointerUp(window, { pointerId: 1 });

    expect(onResize).toHaveBeenCalledTimes(1);
    expect(onResize).toHaveBeenCalledWith({
      chatWidth: CHAT_WIDTH,
      readerWidth: expect.closeTo(1.2095890410958903, 10),
      workspaceWidth: expect.closeTo(0.7904109589041097, 10),
    });
  });

  it("resizes the reader and workspace columns from the keyboard", () => {
    const onResize = vi.fn();
    render(
      <ResizableColumns chatWidth={CHAT_WIDTH} readerWidth={READER_WIDTH} workspaceWidth={WORKSPACE_WIDTH} onResize={onResize}>
        <div>Chat</div>
        <div>Reader</div>
        <div>Workspace</div>
      </ResizableColumns>
    );

    const divider = screen.getByRole("separator", { name: "Resize reader and workspace" });
    divider.focus();
    fireEvent.keyDown(divider, { key: "ArrowRight" });

    expect(onResize).toHaveBeenCalledWith({
      chatWidth: CHAT_WIDTH,
      readerWidth: expect.closeTo(1.2, 10),
      workspaceWidth: expect.closeTo(0.8, 10),
    });
  });
});

