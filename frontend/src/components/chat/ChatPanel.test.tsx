import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
        sessionId={"sess-test"}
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
      sessionId: "sess-test",
      attachments: [file],
      signal: expect.any(AbortSignal),
    });
    expect(streamChatMock.mock.calls[0]).toHaveLength(1);
    expect(onClearLogs).toHaveBeenCalledWith("project-1");
    expect(onMessageSent).toHaveBeenCalledTimes(1);
  });

  it("forwards structured runtime logs to workspace panel", async () => {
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
          project_uuid: "project-1",
          session_id: "sess_1",
          run_id: "run_1",
          trace_id: "trace_1",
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
      expect(onLog).toHaveBeenCalledWith("project-1", {
        type: "log",
        kind: "operate",
        title: "Loaded runtime context",
        detail: "Workspace, project state, and supporting context are ready for execution.",
        text: "Loaded runtime context — Workspace, project state, and supporting context are ready for execution.",
        timestamp: "2026-05-01T00:00:00Z",
        project_uuid: "project-1",
        session_id: "sess_1",
        run_id: "run_1",
        trace_id: "trace_1",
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

  it("aborts active stream when activeProject changes", async () => {
    let capturedSignal: AbortSignal | undefined;

    streamChatMock.mockImplementation(async function* (params: { signal?: AbortSignal }) {
      capturedSignal = params.signal;
      await new Promise(() => {});
    });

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

    const editor = container.querySelector('[contenteditable="true"]');
    if (!(editor instanceof HTMLDivElement)) {
      throw new Error("Expected editable chat composer");
    }

    editor.textContent = "hello";
    fireEvent.input(editor);
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(streamChatMock).toHaveBeenCalledTimes(1);
    });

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
      expect(capturedSignal?.aborted).toBe(true);
    });
  });

  it("does not abort the in-flight stream when a draft session is rebound to the created project", async () => {
    let capturedSignal: AbortSignal | undefined;

    streamChatMock.mockImplementation(async function* (params: { signal?: AbortSignal }) {
      capturedSignal = params.signal;
      yield { eventType: "project", data: { uuid: "project-9" } };
      await new Promise(() => {});
    });

    const onSelectProject = vi.fn();
    const onProjectCreated = vi.fn();
    const { container, rerender } = render(
      <ChatPanel
        activeProject={null}
        sessionId={"sess-draft"}
        onSelectProject={onSelectProject}
        onProjectCreated={onProjectCreated}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    const editor = container.querySelector('[contenteditable="true"]');
    if (!(editor instanceof HTMLDivElement)) {
      throw new Error("Expected editable chat composer");
    }

    editor.textContent = "start";
    fireEvent.input(editor);
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(onSelectProject).toHaveBeenCalledWith("project-9");
    });

    rerender(
      <ChatPanel
        activeProject={"project-9"}
        sessionId={"sess-draft"}
        onSelectProject={onSelectProject}
        onProjectCreated={onProjectCreated}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    expect(capturedSignal?.aborted).toBe(false);
  });

  it("rebinds draft messages to created project after project event", async () => {
    streamChatMock.mockImplementation(async function* () {
      yield { eventType: "project", data: { uuid: "project-9" } };
      yield { eventType: "result", data: { text: "done" } };
    });

    const onSelectProject = vi.fn();
    const onProjectCreated = vi.fn();
    const { container, rerender } = render(
      <ChatPanel
        activeProject={null}
        sessionId={"sess-draft"}
        onSelectProject={onSelectProject}
        onProjectCreated={onProjectCreated}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    const editor = container.querySelector('[contenteditable="true"]');
    if (!(editor instanceof HTMLDivElement)) {
      throw new Error("Expected editable chat composer");
    }

    editor.textContent = "start";
    fireEvent.input(editor);
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(onSelectProject).toHaveBeenCalledWith("project-9");
    });

    rerender(
      <ChatPanel
        activeProject={"project-9"}
        sessionId={"sess-draft"}
        onSelectProject={onSelectProject}
        onProjectCreated={onProjectCreated}
        onLog={vi.fn()}
        onClearLogs={vi.fn()}
        onOpenAttachment={vi.fn()}
        onMessageSent={vi.fn()}
      />
    );

    expect(await screen.findByText("start")).toBeInTheDocument();
    expect(await screen.findByText("done")).toBeInTheDocument();
    expect(onProjectCreated).toHaveBeenCalledTimes(1);
    expect(onProjectCreated).toHaveBeenCalledWith("project-9", "sess-draft");
  });


  it("ignores stale history responses after project switch", async () => {
    let resolveFirst: ((value: { messages: { role: string; content: string }[] }) => void) | undefined;
    let resolveSecond: ((value: { messages: { role: string; content: string }[] }) => void) | undefined;

    fetchProjectMock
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

    const { rerender } = render(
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

    act(() => {
      resolveSecond?.({ messages: [{ role: "assistant", content: "project two" }] });
      resolveFirst?.({ messages: [{ role: "assistant", content: "project one" }] });
    });

    expect(await screen.findByText("project two")).toBeInTheDocument();
    expect(screen.queryByText("project one")).not.toBeInTheDocument();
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
      expect(screen.getAllByText("notes.md")).toHaveLength(2);
    });
  });
});
