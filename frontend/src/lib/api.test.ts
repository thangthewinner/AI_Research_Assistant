import { beforeEach, describe, expect, it, vi } from "vitest";
import { streamChat } from "./api";

describe("streamChat", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("posts multipart form data for chat requests", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => ({
          read: vi
            .fn()
            .mockResolvedValueOnce({
              done: false,
              value: new TextEncoder().encode('event: result\ndata:{"text":"ok"}\n\n'),
            })
            .mockResolvedValueOnce({ done: true, value: undefined }),
          cancel: vi.fn().mockResolvedValue(undefined),
        }),
      },
    });

    vi.stubGlobal("fetch", fetchMock);

    const attachment = new File(["hello"], "notes.txt", { type: "text/plain" });
    const events: Array<{ eventType: string; data: Record<string, unknown> }> = [];

    for await (const event of streamChat({
      agentKey: "@deep-survey",
      message: "summarize this",
      projectUuid: "project-1",
      attachments: [attachment],
    })) {
      events.push(event);
    }

    expect(events).toEqual([{ eventType: "result", data: { text: "ok" } }]);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(options.method).toBe("POST");
    expect(options.headers).toBeUndefined();
    expect(options.body).toBeInstanceOf(FormData);

    const body = options.body as FormData;
    expect(body.get("agent_key")).toBe("@deep-survey");
    expect(body.get("message")).toBe("summarize this");
    expect(body.get("project_uuid")).toBe("project-1");
    expect(body.get("mode")).toBeNull();
    expect(body.getAll("attachments")).toHaveLength(1);
  });
});
