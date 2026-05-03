import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Home from "./page";

const loadWorkspaceFilesMock = vi.fn().mockResolvedValue([]);
const loadPreviewableFileMock = vi.fn();
const openFileMock = vi.fn();
const resizableColumnsPropsMock = vi.fn();
const workspacePanelPropsMock = vi.fn();
const workspaceTreePanelPropsMock = vi.fn();

vi.mock("@/components/workspace/api", () => ({
  loadWorkspaceFiles: (...args: unknown[]) => loadWorkspaceFilesMock(...args),
  loadPreviewableFile: (...args: unknown[]) => loadPreviewableFileMock(...args),
  fileNameFromPath: (path: string) => path.split("/").pop() ?? path,
}));

vi.mock("@/components/workspace/useWorkspaceState", () => ({
  useWorkspaceState: () => ({
    state: { tabs: [{ id: "log", kind: "log", name: "Log" }], activeTabId: "log", selectedPath: null },
    openFile: openFileMock,
    activateTab: vi.fn(),
    closeTab: vi.fn(),
    selectNode: vi.fn(),
    reset: vi.fn(),
  }),
}));

vi.mock("@/components/layout/LeftSidebar", () => ({
  LeftSidebar: ({ collapsed, onToggleCollapsed }: { collapsed: boolean; onToggleCollapsed: () => void }) => (
    <div data-testid="left-sidebar">
      <span>{collapsed ? "Sessions collapsed" : "Sessions expanded"}</span>
      <button type="button" onClick={onToggleCollapsed}>
        Toggle Sessions
      </button>
    </div>
  ),
}));

vi.mock("@/components/layout/ResizableColumns", () => ({
  ResizableColumns: (props: {
    chatWidth: number;
    readerWidth: number;
    workspaceWidth: number;
    onResize: (nextWidths: { chatWidth: number; readerWidth: number; workspaceWidth: number }) => void;
    children: React.ReactNode[];
  }) => {
    resizableColumnsPropsMock(props);
    return (
      <div data-testid="resizable-columns">
        <button
          type="button"
          onClick={() =>
            props.onResize({
              chatWidth: 1.45,
              readerWidth: 1.05,
              workspaceWidth: 0.7,
            })
          }
        >
          Resize columns
        </button>
        {props.children}
      </div>
    );
  },
}));

vi.mock("@/components/chat/ChatPanel", () => ({
  ChatPanel: ({
    onSelectProject,
    onOpenAttachment,
    onMessageSent,
    onLog,
  }: {
    onSelectProject: (uuid: string | null) => void;
    onOpenAttachment: (path: string) => void;
    onMessageSent: () => void;
    onLog: (
      projectKey: string,
      entry: {
        type: "log";
        kind: "operate";
        title: string;
        detail: string;
        text: string;
        timestamp: string;
      }
    ) => void;
  }) => (
    <div data-testid="chat-panel">
      <button type="button" onClick={() => onSelectProject("project-1")}>
        Select project 1
      </button>
      <button type="button" onClick={() => onSelectProject("project-2")}>
        Select project 2
      </button>
      <button type="button" onClick={() => onOpenAttachment("user_data/paper.pdf")}>
        Open attachment
      </button>
      <button
        type="button"
        onClick={() =>
          onLog("project-1", {
            type: "log",
            kind: "operate",
            title: "Loaded runtime context",
            detail: "Workspace is ready.",
            text: "Loaded runtime context — Workspace is ready.",
            timestamp: "2026-05-01T00:00:00Z",
          })
        }
      >
        Append project 1 log
      </button>
      <button
        type="button"
        onClick={() =>
          onLog("project-2", {
            type: "log",
            kind: "operate",
            title: "Loaded runtime context",
            detail: "Workspace is ready for second project.",
            text: "Loaded runtime context — Workspace is ready for second project.",
            timestamp: "2026-05-02T00:00:00Z",
          })
        }
      >
        Append project 2 log
      </button>
      <button type="button" onClick={onMessageSent}>
        Message sent
      </button>
    </div>
  ),
}));

vi.mock("@/components/workspace/WorkspacePanel", () => ({
  WorkspacePanel: (props: unknown) => {
    workspacePanelPropsMock(props);
    return <div data-testid="reader-panel">ReaderPanel</div>;
  },
}));

vi.mock("@/components/workspace/WorkspaceTreePanel", () => ({
  WorkspaceTreePanel: (props: unknown) => {
    workspaceTreePanelPropsMock(props);
    return <div data-testid="workspace-tree-panel">WorkspaceTreePanel</div>;
  },
}));

describe("Home", () => {
  it("renders sessions, chat, reader, and workspace tree regions", () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    render(<Home />);

    expect(screen.getByTestId("left-sidebar")).toBeInTheDocument();
    expect(screen.getByTestId("chat-panel")).toBeInTheDocument();
    expect(screen.getByTestId("reader-panel")).toBeInTheDocument();
    expect(screen.getByTestId("workspace-tree-panel")).toBeInTheDocument();
  });

  it("toggles Sessions rail collapse state", () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    render(<Home />);

    expect(screen.getByText("Sessions expanded")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Toggle Sessions" }));
    expect(screen.getByText("Sessions collapsed")).toBeInTheDocument();
  });

  it("opens reader tabs from chat attachments", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([
      { name: "paper.pdf", path: "user_data/paper.pdf", size: 1234, ext: ".pdf", previewKind: "pdf" },
    ]);

    render(<Home />);
    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(loadWorkspaceFilesMock).toHaveBeenCalledWith("project-1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Open attachment" }));

    expect(openFileMock).toHaveBeenCalledWith({
      id: "file:user_data/paper.pdf",
      kind: "file",
      path: "user_data/paper.pdf",
      name: "paper.pdf",
      previewKind: "pdf",
    });
  });

  it("refreshes workspace files after successful send", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    render(<Home />);
    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(loadWorkspaceFilesMock).toHaveBeenCalledWith("project-1");
    });

    const callsBeforeSend = loadWorkspaceFilesMock.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Message sent" }));

    await waitFor(() => {
      expect(loadWorkspaceFilesMock.mock.calls.length).toBeGreaterThan(callsBeforeSend);
    });
  });

  it("keeps reader and workspace sections stretched to full height", () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    const { container } = render(<Home />);

    const sections = container.querySelectorAll("section");
    expect(sections[0]).toHaveClass("h-full");
    expect(sections[1]).toHaveClass("h-full");
  });

  it("updates all three column widths when resizable layout reports drag", () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    render(<Home />);

    expect(resizableColumnsPropsMock).toHaveBeenLastCalledWith(
      expect.objectContaining({
        chatWidth: 1.2,
        readerWidth: 1.1,
        workspaceWidth: 0.9,
      })
    );

    fireEvent.click(screen.getByRole("button", { name: "Resize columns" }));

    expect(resizableColumnsPropsMock).toHaveBeenLastCalledWith(
      expect.objectContaining({
        chatWidth: 1.45,
        readerWidth: 1.05,
        workspaceWidth: 0.7,
      })
    );
  });

  it("keeps logs per project instead of globally", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    render(<Home />);

    fireEvent.click(screen.getByRole("button", { name: "Append project 1 log" }));
    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(workspacePanelPropsMock).toHaveBeenLastCalledWith(
        expect.objectContaining({
          logs: [expect.objectContaining({ detail: "Workspace is ready." })],
        })
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Append project 2 log" }));
    fireEvent.click(screen.getByRole("button", { name: "Select project 2" }));

    await waitFor(() => {
      expect(workspacePanelPropsMock).toHaveBeenLastCalledWith(
        expect.objectContaining({
          logs: [expect.objectContaining({ detail: "Workspace is ready for second project." })],
        })
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(workspacePanelPropsMock).toHaveBeenLastCalledWith(
        expect.objectContaining({
          logs: [expect.objectContaining({ detail: "Workspace is ready." })],
        })
      );
    });
  });

  it("ignores stale workspace loads after project switch", async () => {
    let resolveFirst!: (value: { name: string; path: string; size: number; ext: string; previewKind: string }[]) => void;
    let resolveSecond!: (value: { name: string; path: string; size: number; ext: string; previewKind: string }[]) => void;

    loadWorkspaceFilesMock
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveFirst = resolve;
          })
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveSecond = resolve;
          })
      );

    render(<Home />);
    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));
    fireEvent.click(screen.getByRole("button", { name: "Select project 2" }));

    act(() => {
      resolveSecond([{ name: "b.md", path: "deliverables/b.md", size: 1, ext: ".md", previewKind: "text" }]);
      resolveFirst([{ name: "a.md", path: "deliverables/a.md", size: 1, ext: ".md", previewKind: "text" }]);
    });

    await waitFor(() => {
      expect(workspaceTreePanelPropsMock).toHaveBeenLastCalledWith(
        expect.objectContaining({
          files: [expect.objectContaining({ path: "deliverables/b.md" })],
        })
      );
    });
  });
});

