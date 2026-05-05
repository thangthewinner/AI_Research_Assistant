import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Home from "./page";

const loadWorkspaceFilesMock = vi.fn().mockResolvedValue([]);
const loadPreviewableFileMock = vi.fn();
const fetchProjectRuntimeEventsMock = vi.fn().mockResolvedValue({ events: [] });
const openFileMock = vi.fn();
const resizableColumnsPropsMock = vi.fn();
const workspacePanelPropsMock = vi.fn();
const workspaceTreePanelPropsMock = vi.fn();

vi.mock("@/components/workspace/api", () => ({
  loadWorkspaceFiles: (...args: unknown[]) => loadWorkspaceFilesMock(...args),
  loadPreviewableFile: (...args: unknown[]) => loadPreviewableFileMock(...args),
  fileNameFromPath: (path: string) => path.split("/").pop() ?? path,
}));

vi.mock("@/lib/api", () => ({
  fetchProjectRuntimeEvents: (...args: unknown[]) => fetchProjectRuntimeEventsMock(...args),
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
    sessionId,
    onSelectProject,
    onOpenAttachment,
    onMessageSent,
    onLog,
  }: {
    sessionId?: string;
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
        agent?: string;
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
            project_uuid: "project-1",
            session_id: "sess_live_project_1",
            run_id: "run_live_project_1",
            trace_id: "trace_live_project_1",
            agent: "data_analysis",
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
      <button
        type="button"
        onClick={() => onMessageSent()}
      >
        Message sent
      </button>
      <div data-testid="chat-session-id">{sessionId ?? "no-session"}</div>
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
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });
    render(<Home />);

    expect(screen.getByTestId("left-sidebar")).toBeInTheDocument();
    expect(screen.getByTestId("chat-panel")).toBeInTheDocument();
    expect(screen.getByTestId("reader-panel")).toBeInTheDocument();
    expect(screen.getByTestId("workspace-tree-panel")).toBeInTheDocument();
  });

  it("toggles Sessions rail collapse state", () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });
    render(<Home />);

    expect(screen.getByText("Sessions expanded")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Toggle Sessions" }));
    expect(screen.getByText("Sessions collapsed")).toBeInTheDocument();
  });

  it("opens reader tabs from chat attachments", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([
      { name: "paper.pdf", path: "user_data/paper.pdf", size: 1234, ext: ".pdf", previewKind: "pdf" },
    ]);
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });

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
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });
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
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });
    const { container } = render(<Home />);

    const sections = container.querySelectorAll("section");
    expect(sections[0]).toHaveClass("h-full");
    expect(sections[1]).toHaveClass("h-full");
  });

  it("updates all three column widths when resizable layout reports drag", () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });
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
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });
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

  it("hydrates persisted runtime logs after project selection without wiping appended live logs", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    fetchProjectRuntimeEventsMock.mockResolvedValue({
      events: [
        {
          project_uuid: "project-1",
          session_id: "sess_1",
          run_id: "run_1",
          trace_id: "trace_1",
          timestamp: "2026-05-03T10:00:00Z",
          event_type: "runtime.parse_intent",
          agent_name: "data_analysis",
          status: "running",
          metadata: {
            type: "log",
            kind: "analyze",
            title: "Parsed request intent",
            detail: "The system identified the request type and selected the execution path.",
            text: "Parsed request intent — The system identified the request type and selected the execution path.",
            step: "parse_intent",
            step_number: 1,
            total_steps: 4,
          },
        },
        {
          project_uuid: "project-1",
          session_id: "sess_1",
          run_id: "run_1",
          trace_id: "trace_1",
          timestamp: "2026-05-03T10:01:00Z",
          event_type: "runtime.result",
          agent_name: "data_analysis",
          status: "success",
          metadata: {
            type: "result",
            text: "ignored result event",
          },
        },
      ],
    });

    render(<Home />);

    fireEvent.click(screen.getByRole("button", { name: "Append project 1 log" }));
    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(fetchProjectRuntimeEventsMock).toHaveBeenCalledWith("project-1", expect.any(String));
    });

    await waitFor(() => {
      expect(workspacePanelPropsMock).toHaveBeenLastCalledWith(
        expect.objectContaining({
          logs: [
            expect.objectContaining({ detail: "Workspace is ready." }),
            expect.objectContaining({
              detail: "The system identified the request type and selected the execution path.",
              project_uuid: "project-1",
              session_id: "sess_1",
              run_id: "run_1",
              trace_id: "trace_1",
              step: "parse_intent",
              step_number: 1,
              total_steps: 4,
            }),
          ],
        })
      );
    });

    const latestCall = workspacePanelPropsMock.mock.calls.at(-1)?.[0] as {
      logs: Array<{ detail: string; session_id?: string; run_id?: string; trace_id?: string; project_uuid?: string }>;
    };
    expect(latestCall.logs).toHaveLength(2);
    expect(latestCall.logs[1]).toMatchObject({
      project_uuid: "project-1",
      session_id: "sess_1",
      run_id: "run_1",
      trace_id: "trace_1",
    });
  });

  it("deduplicates hydrated logs that match live streamed logs", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    fetchProjectRuntimeEventsMock.mockResolvedValue({
      events: [
        {
          project_uuid: "project-1",
          session_id: "sess_live_project_1",
          run_id: "run_live_project_1",
          trace_id: "trace_live_project_1",
          timestamp: "2026-05-01T00:00:00Z",
          event_type: "runtime.load_context",
          agent_name: "data_analysis",
          status: "running",
          metadata: {
            type: "log",
            kind: "operate",
            title: "Loaded runtime context",
            detail: "Workspace is ready.",
            text: "Loaded runtime context — Workspace is ready.",
          },
        },
      ],
    });

    render(<Home />);

    fireEvent.click(screen.getByRole("button", { name: "Append project 1 log" }));
    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(fetchProjectRuntimeEventsMock).toHaveBeenCalledWith("project-1", expect.any(String));
    });

    await waitFor(() => {
      const latestCall = workspacePanelPropsMock.mock.calls.at(-1)?.[0] as {
        logs: Array<{ detail: string; session_id?: string; run_id?: string; trace_id?: string; project_uuid?: string }>;
      };
      expect(latestCall.logs).toEqual([
        expect.objectContaining({
          detail: "Workspace is ready.",
          project_uuid: "project-1",
          session_id: "sess_live_project_1",
          run_id: "run_live_project_1",
          trace_id: "trace_live_project_1",
        }),
      ]);
    });
  });

  it("keeps distinct logs when payload text matches but runtime identities differ", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    fetchProjectRuntimeEventsMock.mockResolvedValue({
      events: [
        {
          project_uuid: "project-1",
          session_id: "sess_persisted_project_1",
          run_id: "run_persisted_project_1",
          trace_id: "trace_persisted_project_1",
          timestamp: "2026-05-01T00:00:00Z",
          event_type: "runtime.load_context",
          agent_name: "data_analysis",
          status: "running",
          metadata: {
            type: "log",
            kind: "operate",
            title: "Loaded runtime context",
            detail: "Workspace is ready.",
            text: "Loaded runtime context — Workspace is ready.",
          },
        },
      ],
    });

    render(<Home />);

    fireEvent.click(screen.getByRole("button", { name: "Append project 1 log" }));
    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(fetchProjectRuntimeEventsMock).toHaveBeenCalledWith("project-1", expect.any(String));
    });

    await waitFor(() => {
      const latestCall = workspacePanelPropsMock.mock.calls.at(-1)?.[0] as {
        logs: Array<{ detail: string; session_id?: string; run_id?: string; trace_id?: string; project_uuid?: string }>;
      };
      expect(latestCall.logs).toHaveLength(2);
      expect(latestCall.logs[0]).toMatchObject({
        project_uuid: "project-1",
        session_id: "sess_live_project_1",
        run_id: "run_live_project_1",
        trace_id: "trace_live_project_1",
      });
      expect(latestCall.logs[1]).toMatchObject({
        project_uuid: "project-1",
        session_id: "sess_persisted_project_1",
        run_id: "run_persisted_project_1",
        trace_id: "trace_persisted_project_1",
      });
    });
  });

  it("hydrates runtime logs for the active project session after send", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });
    render(<Home />);

    fireEvent.click(screen.getByRole("button", { name: "Select project 1" }));

    await waitFor(() => {
      expect(fetchProjectRuntimeEventsMock).toHaveBeenCalledWith("project-1", expect.any(String));
    });

    const sessionId = screen.getByTestId("chat-session-id").textContent;
    if (!sessionId || sessionId === "no-session") {
      throw new Error("Expected active chat session id");
    }

    fireEvent.click(screen.getByRole("button", { name: "Message sent" }));

    await waitFor(() => {
      expect(fetchProjectRuntimeEventsMock).toHaveBeenLastCalledWith("project-1", sessionId);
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
    fetchProjectRuntimeEventsMock.mockResolvedValue({ events: [] });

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

