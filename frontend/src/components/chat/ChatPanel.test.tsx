import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ChatPanel } from "./ChatPanel";

const fetchProjectMock = vi.fn();
const streamChatMock = vi.fn();

vi.mock("@/lib/api", () => ({
  fetchProject: (...args: unknown[]) => fetchProjectMock(...args),
  streamChat: (...args: unknown[]) => streamChatMock(...args),
}));

describe("ChatPanel", () => {
  beforeEach(() => {
    fetchProjectMock.mockReset();
    streamChatMock.mockReset();
    fetchProjectMock.mockResolvedValue({ messages: [] });
    streamChatMock.mockImplementation(async function* () {});
  });

  it("removes legacy routing controls from the composer", async () => {
    render(
      <ChatPanel
        activeProject={"project-1"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(fetchProjectMock).toHaveBeenCalledWith("project-1");
    });

    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /execute plan/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Ask" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Plan" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Execute" })).not.toBeInTheDocument();
  });

  it("shows a visible upload files action in the composer", async () => {
    render(
      <ChatPanel
        activeProject={"project-1"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(fetchProjectMock).toHaveBeenCalledWith("project-1");
    });

    expect(screen.getByRole("button", { name: /upload files/i })).toBeInTheDocument();
  });

  it("streams chat without a mode argument and sends pending attachments", async () => {
    const onClearLogs = vi.fn();
    const onMessageSent = vi.fn();
    const file = new File(["hello"], "notes.txt", { type: "text/plain" });
    const { container } = render(
      <ChatPanel
        activeProject={"project-1"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={vi.fn()}
        onClearLogs={onClearLogs}
        onOpenAttachment={vi.fn()}
        onMessageSent={onMessageSent}
      />
    );

    const fileInput = container.querySelector('input[type="file"]');
    if (!(fileInput instanceof HTMLInputElement)) {
      throw new Error("Expected attachment input");
    }

    fireEvent.change(fileInput, { target: { files: [file] } });
    expect(screen.getByText("notes.txt")).toBeInTheDocument();

    const editor = container.querySelector('[contenteditable="true"]');
    if (!(editor instanceof HTMLDivElement)) {
      throw new Error("Expected editable chat composer");
    }

    editor.textContent = "hello world";
    fireEvent.input(editor);
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(streamChatMock).toHaveBeenCalledTimes(1);
    });

    const [params] = streamChatMock.mock.calls[0];
    expect(params).toEqual({
      agentKey: "",
      message: "hello world",
      projectUuid: "project-1",
      attachments: [file],
      signal: expect.any(AbortSignal),
    });
    expect(streamChatMock.mock.calls[0]).toHaveLength(1);
    expect(onClearLogs).toHaveBeenCalledTimes(1);
    expect(onMessageSent).toHaveBeenCalledTimes(1);
  });

  it("forwards structured runtime logs to the workspace panel", async () => {
    const onLog = vi.fn();
    streamChatMock.mockImplementation(async function* () {
      yield {
        eventType: "log",
        data: {
          type: "log",
          kind: "operate",
          title: "Loaded runtime context",
          detail: "Workspace, project state, and supporting context are ready for execution.",
          text: "Loaded runtime context — Workspace, project state, and supporting context are ready for execution.",
          timestamp: "2026-05-01T00:00:00Z",
          agent: "deep_survey",
          step: "load_context",
          step_number: 2,
          total_steps: 4,
        },
      };
      yield { eventType: "result", data: { type: "result", text: "done" } };
    });

    const { container } = render(
      <ChatPanel
        activeProject={"project-1"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={onLog}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    const editor = container.querySelector('[contenteditable="true"]');
    if (!(editor instanceof HTMLDivElement)) {
      throw new Error("Expected editable chat composer");
    }

    editor.textContent = "hello world";
    fireEvent.input(editor);
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(onLog).toHaveBeenCalledWith({
        type: "log",
        kind: "operate",
        title: "Loaded runtime context",
        detail: "Workspace, project state, and supporting context are ready for execution.",
        text: "Loaded runtime context — Workspace, project state, and supporting context are ready for execution.",
        timestamp: "2026-05-01T00:00:00Z",
        agent: "deep_survey",
        step: "load_context",
        step_number: 2,
        total_steps: 4,
      });
    });
  });

  it("opens committed attachments with their workspace path", async () => {
    const onOpenAttachment = vi.fn();
    fetchProjectMock.mockResolvedValue({
      messages: [
        {
          role: "user",
          content: "Please review this",
          attachments: [
            {
              name: "paper.pdf",
              path: "user_data/paper.pdf",
              content_type: "application/pdf",
              size_bytes: 1234,
            },
          ],
        },
      ],
    });

    render(
      <ChatPanel
        activeProject={"project-1"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={onOpenAttachment}
        onMessageSent={vi.fn()}
      />
    );

    fireEvent.click(await screen.findByRole("button", { name: /paper\.pdf/i }));

    expect(onOpenAttachment).toHaveBeenCalledWith("user_data/paper.pdf");
  });

  it("drops pending attachments when activeProject changes", async () => {
    const file = new File(["hello"], "notes.md", { type: "text/markdown" });
    const { container, rerender } = render(
      <ChatPanel
        activeProject={"one"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    const fileInput = container.querySelector('input[type="file"]');
    if (!(fileInput instanceof HTMLInputElement)) {
      throw new Error("Expected attachment input");
    }

    fireEvent.change(fileInput, { target: { files: [file] } });
    expect(screen.getByText("notes.md")).toBeInTheDocument();

    rerender(
      <ChatPanel
        activeProject={"two"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.queryByText("notes.md")).not.toBeInTheDocument();
    });
  });

  it("preserves pending attachments when send fails", async () => {
    streamChatMock.mockImplementation(async function* () {
      throw new Error("network failed");
    });

    const file = new File(["hello"], "notes.md", { type: "text/markdown" });
    const { container } = render(
      <ChatPanel
        activeProject={"project-1"}
        onSelectProject={vi.fn()}
        onProjectCreated={vi.fn()}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    const fileInput = container.querySelector('input[type="file"]');
    if (!(fileInput instanceof HTMLInputElement)) {
      throw new Error("Expected attachment input");
    }

    fireEvent.change(fileInput, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(screen.getByText("notes.md")).toBeInTheDocument();
    });
  });
});
