import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchProjects, streamChat, type ChatStreamEvent } from "./api";

describe("fetchProjects", () => {
  it("forwards caller abort signals to fetch", async () => {
    const controller = new AbortController();
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      expect(init?.signal).toBeInstanceOf(AbortSignal);
      expect(init?.signal?.aborted).toBe(false);

      controller.abort("caller-aborted");

      expect(init?.signal?.aborted).toBe(true);
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    vi.stubGlobal("fetch", fetchMock);

    await fetchProjects({ signal: controller.signal } as never);

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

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
    const events: ChatStreamEvent[] = [];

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
    expect(body.get("session_id")).toBeNull();
    expect(body.getAll("attachments")).toHaveLength(1);
  });

  it("parses structured runtime log events", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => ({
          read: vi
            .fn()
            .mockResolvedValueOnce({
              done: false,
              value: new TextEncoder().encode(
                'event: log\ndata:{"type":"log","kind":"analyze","title":"Parsed request intent","detail":"The system identified the request type.","text":"Parsed request intent — The system identified the request type.","timestamp":"2026-05-01T00:00:00Z","agent":"deep_survey","step":"parse_intent","step_number":1,"total_steps":4}\n\n'
              ),
            })
            .mockResolvedValueOnce({ done: true, value: undefined }),
          cancel: vi.fn().mockResolvedValue(undefined),
        }),
      },
    });

    vi.stubGlobal("fetch", fetchMock);

    const events: ChatStreamEvent[] = [];
    for await (const event of streamChat({
      agentKey: "deep_survey",
      message: "hello",
      projectUuid: "project-1",
    })) {
      events.push(event);
    }

    expect(events).toEqual([
      {
        eventType: "log",
        data: {
          type: "log",
          kind: "analyze",
          title: "Parsed request intent",
          detail: "The system identified the request type.",
          text: "Parsed request intent — The system identified the request type.",
          timestamp: "2026-05-01T00:00:00Z",
          agent: "deep_survey",
          step: "parse_intent",
          step_number: 1,
          total_steps: 4,
        },
      },
    ]);
  });

  it("parses multiline data frames as one JSON payload", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => ({
          read: vi
            .fn()
            .mockResolvedValueOnce({
              done: false,
              value: new TextEncoder().encode(
                'event: result\n' +
                  'data:{"text":"hello",\n' +
                  'data:"meta":{"lines":["one","two"]}}\n\n'
              ),
            })
            .mockResolvedValueOnce({ done: true, value: undefined }),
          cancel: vi.fn().mockResolvedValue(undefined),
        }),
      },
    });

    vi.stubGlobal("fetch", fetchMock);

    const events: ChatStreamEvent[] = [];
    for await (const event of streamChat({
      agentKey: "deep_survey",
      message: "hello",
      projectUuid: "project-1",
    })) {
      events.push(event);
    }

    expect(events).toEqual([
      { eventType: "result", data: { text: "hello", meta: { lines: ["one", "two"] } } },
    ]);
  });

  it("parses frames split across read chunks", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => ({
          read: vi
            .fn()
            .mockResolvedValueOnce({
              done: false,
              value: new TextEncoder().encode('event: result\ndata:{"text":"hel'),
            })
            .mockResolvedValueOnce({
              done: false,
              value: new TextEncoder().encode('lo"}\n\n'),
            })
            .mockResolvedValueOnce({ done: true, value: undefined }),
          cancel: vi.fn().mockResolvedValue(undefined),
        }),
      },
    });

    vi.stubGlobal("fetch", fetchMock);

    const events: ChatStreamEvent[] = [];
    for await (const event of streamChat({
      agentKey: "deep_survey",
      message: "hello",
      projectUuid: "project-1",
    })) {
      events.push(event);
    }

    expect(events).toEqual([{ eventType: "result", data: { text: "hello" } }]);
  });

  it("normalizes bare carriage returns in SSE streams", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => ({
          read: vi
            .fn()
            .mockResolvedValueOnce({
              done: false,
              value: new TextEncoder().encode('event: result\rdata:{"text":"ok"}\r\r'),
            })
            .mockResolvedValueOnce({ done: true, value: undefined }),
          cancel: vi.fn().mockResolvedValue(undefined),
        }),
      },
    });

    vi.stubGlobal("fetch", fetchMock);

    const events: ChatStreamEvent[] = [];
    for await (const event of streamChat({
      agentKey: "deep_survey",
      message: "hello",
      projectUuid: "project-1",
    })) {
      events.push(event);
    }

    expect(events).toEqual([{ eventType: "result", data: { text: "ok" } }]);
  });

  it("ignores malformed frames without dropping later events", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => ({
          read: vi
            .fn()
            .mockResolvedValueOnce({
              done: false,
              value: new TextEncoder().encode(
                'event: result\ndata:{bad json}\n\n' +
                  'event: log\ndata:{"type":"log","kind":"operate","title":"ok","detail":"ok","text":"ok","timestamp":"2026-05-02T00:00:00Z"}\n\n'
              ),
            })
            .mockResolvedValueOnce({ done: true, value: undefined }),
          cancel: vi.fn().mockResolvedValue(undefined),
        }),
      },
    });

    vi.stubGlobal("fetch", fetchMock);

    const events: ChatStreamEvent[] = [];
    for await (const event of streamChat({
      agentKey: "deep_survey",
      message: "hello",
      projectUuid: "project-1",
    })) {
      events.push(event);
    }

    expect(events).toEqual([
      {
        eventType: "log",
        data: {
          type: "log",
          kind: "operate",
          title: "ok",
          detail: "ok",
          text: "ok",
          timestamp: "2026-05-02T00:00:00Z",
        },
      },
    ]);
  });
});
