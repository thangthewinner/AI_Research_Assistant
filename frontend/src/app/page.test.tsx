import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Home from "./page";

const loadWorkspaceFilesMock = vi.fn().mockResolvedValue([]);
const loadPreviewableFileMock = vi.fn();
const openFileMock = vi.fn();

vi.mock("@/components/workspace/api", () => ({
  loadWorkspaceFiles: (...args: unknown[]) => loadWorkspaceFilesMock(...args),
  loadPreviewableFile: (...args: unknown[]) => loadPreviewableFileMock(...args),
  toPreviewKind: () => "text",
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

vi.mock("@/components/chat/ChatPanel", () => ({
  ChatPanel: ({
    onSelectProject,
    onOpenAttachment,
    onMessageSent,
  }: {
    onSelectProject: (uuid: string | null) => void;
    onOpenAttachment: (path: string) => void;
    onMessageSent: () => void;
  }) => (
    <div data-testid="chat-panel">
      <button type="button" onClick={() => onSelectProject("project-1")}>
        Select project
      </button>
      <button type="button" onClick={() => onOpenAttachment("user_data/paper.pdf")}>
        Open attachment
      </button>
      <button type="button" onClick={onMessageSent}>
        Message sent
      </button>
    </div>
  ),
}));

vi.mock("@/components/workspace/WorkspacePanel", () => ({
  WorkspacePanel: () => <div data-testid="reader-panel">ReaderPanel</div>,
}));

vi.mock("@/components/workspace/WorkspaceTreePanel", () => ({
  WorkspaceTreePanel: () => <div data-testid="workspace-tree-panel">WorkspaceTreePanel</div>,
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

  it("toggles the Sessions rail collapse state", () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    render(<Home />);

    expect(screen.getByText("Sessions expanded")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Toggle Sessions" }));
    expect(screen.getByText("Sessions collapsed")).toBeInTheDocument();
  });

  it("opens reader tabs from chat attachments", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([{ name: "paper.pdf", path: "user_data/paper.pdf", size: 1234, ext: ".pdf" }]);

    render(<Home />);
    fireEvent.click(screen.getByRole("button", { name: "Select project" }));

    await waitFor(() => {
      expect(loadWorkspaceFilesMock).toHaveBeenCalledWith("project-1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Open attachment" }));

    expect(openFileMock).toHaveBeenCalledWith({
      id: "file:user_data/paper.pdf",
      kind: "file",
      path: "user_data/paper.pdf",
      name: "paper.pdf",
      previewKind: "text",
    });
  });

  it("refreshes workspace files after a successful send", async () => {
    loadWorkspaceFilesMock.mockResolvedValue([]);
    render(<Home />);
    fireEvent.click(screen.getByRole("button", { name: "Select project" }));

    await waitFor(() => {
      expect(loadWorkspaceFilesMock).toHaveBeenCalledWith("project-1");
    });

    const callsBeforeSend = loadWorkspaceFilesMock.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Message sent" }));

    await waitFor(() => {
      expect(loadWorkspaceFilesMock.mock.calls.length).toBeGreaterThan(callsBeforeSend);
    });
  });
});
