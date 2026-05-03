import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ChatComposer } from "./ChatComposer";

function fileOf(name: string, size: number, type: string) {
  return new File([new Uint8Array(size)], name, { type });
}

describe("ChatComposer", () => {
  it("renders pending attachments and sends them with the message", async () => {
    const file = new File(["hello"], "notes.txt", { type: "text/plain" });
    const onSend = vi.fn().mockResolvedValue(undefined);

    const { container } = render(
      <ChatComposer
        streaming={false}
        pendingAttachments={[file]}
        onPendingAttachmentsChange={vi.fn()}
        onSend={onSend}
      />
    );

    expect(screen.getByText("notes.txt")).toBeInTheDocument();

    const editor = container.querySelector('[contenteditable="true"]');
    if (!(editor instanceof HTMLDivElement)) {
      throw new Error("Expected editable chat composer");
    }

    await act(async () => {
      editor.textContent = "hello world";
      fireEvent.input(editor);
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /send message/i })).toBeEnabled();
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /send message/i }));
    });

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledWith({
        text: "hello world",
        agentKey: "",
        attachments: [file],
      });
    });
  });

  it("keeps only files within the remaining 5-file quota", async () => {
    const existing = [
      fileOf("one.txt", 1, "text/plain"),
      fileOf("two.txt", 1, "text/plain"),
      fileOf("three.txt", 1, "text/plain"),
      fileOf("four.txt", 1, "text/plain"),
    ];
    const onPendingAttachmentsChange = vi.fn();
    const { container } = render(
      <ChatComposer
        streaming={false}
        pendingAttachments={existing}
        onPendingAttachmentsChange={onPendingAttachmentsChange}
        onSend={vi.fn().mockResolvedValue(undefined)}
      />
    );

    const input = container.querySelector('input[type="file"]');
    if (!(input instanceof HTMLInputElement)) {
      throw new Error("Expected attachment input");
    }

    const valid = fileOf("notes.md", 5, "text/markdown");
    const oversize = fileOf("huge.pdf", 10 * 1024 * 1024 + 1, "application/pdf");
    const unsupported = fileOf("script.exe", 5, "application/octet-stream");

    fireEvent.change(input, { target: { files: [valid, oversize, unsupported] } });

    await waitFor(() => {
      expect(onPendingAttachmentsChange).toHaveBeenCalledWith([...existing, valid]);
    });
  });

  it("allows attachment-only sends", async () => {
    const file = new File(["hello"], "notes.txt", { type: "text/plain" });
    const onSend = vi.fn().mockResolvedValue(undefined);

    render(
      <ChatComposer
        streaming={false}
        pendingAttachments={[file]}
        onPendingAttachmentsChange={vi.fn()}
        onSend={onSend}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledWith({
        text: "",
        agentKey: "",
        attachments: [file],
      });
    });
  });

  it("shows agent options immediately when pressing the Mention button", async () => {
    render(
      <ChatComposer
        streaming={false}
        pendingAttachments={[]}
        onPendingAttachmentsChange={vi.fn()}
        onSend={vi.fn().mockResolvedValue(undefined)}
      />
    );

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /mention/i }));
    });

    expect(screen.getByRole("button", { name: /@deep-survey/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /@paper-writing/i })).toBeInTheDocument();
  });

  it("keeps Mention before Upload files in the toolbar", () => {
    render(
      <ChatComposer
        streaming={false}
        pendingAttachments={[]}
        onPendingAttachmentsChange={vi.fn()}
        onSend={vi.fn().mockResolvedValue(undefined)}
      />
    );

    const uploadButton = screen.getByRole("button", { name: /upload files/i });
    const mentionButton = screen.getByRole("button", { name: /mention/i });

    const toolbar = uploadButton.parentElement;
    if (!toolbar) {
      throw new Error("Expected composer toolbar");
    }

    expect(Array.from(toolbar.children).indexOf(mentionButton)).toBeLessThan(
      Array.from(toolbar.children).indexOf(uploadButton)
    );
  });
});
