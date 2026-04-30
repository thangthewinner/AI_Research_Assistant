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

function mockGridRect(grid: HTMLDivElement) {
  Object.defineProperty(grid, "getBoundingClientRect", {
    configurable: true,
    value: () => ({
      left: 100,
      top: 0,
      width: 600,
      height: 400,
      right: 700,
      bottom: 400,
      x: 100,
      y: 0,
      toJSON: () => ({}),
    }),
  });
}

describe("ResizableColumns", () => {
  it("drags the chat divider to update the chat width directly", () => {
    Object.defineProperty(window, "PointerEvent", {
      configurable: true,
      writable: true,
      value: TestPointerEvent,
    });

    const onResize = vi.fn();
    const { container } = render(
      <ResizableColumns chatWidth={1.2} readerWidth={1.1} workspaceWidth={0.9} onResize={onResize}>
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

    const divider = screen.getByRole("separator", { name: "Resize chat and reader" });

    fireEvent.pointerDown(divider, { clientX: 400, pointerId: 1 });
    fireEvent.pointerMove(window, { clientX: 520, pointerId: 1 });
    fireEvent.pointerUp(window, { pointerId: 1 });

    expect(onResize).toHaveBeenCalledTimes(1);
    expect(onResize.mock.calls[0]?.[0]).toBe("chat");
    expect(onResize.mock.calls[0]?.[1]).toBeCloseTo(2.24, 6);
  });

  it("drags the reader divider to update the reader width directly", () => {
    Object.defineProperty(window, "PointerEvent", {
      configurable: true,
      writable: true,
      value: TestPointerEvent,
    });

    const onResize = vi.fn();
    const { container } = render(
      <ResizableColumns chatWidth={1.2} readerWidth={1.1} workspaceWidth={0.9} onResize={onResize}>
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

    fireEvent.pointerDown(divider, { clientX: 520, pointerId: 1 });
    fireEvent.pointerMove(window, { clientX: 580, pointerId: 1 });
    fireEvent.pointerUp(window, { pointerId: 1 });

    expect(onResize).toHaveBeenCalledTimes(1);
    expect(onResize.mock.calls[0]?.[0]).toBe("reader");
    expect(onResize.mock.calls[0]?.[1]).toBeCloseTo(1.36, 6);
  });
});
