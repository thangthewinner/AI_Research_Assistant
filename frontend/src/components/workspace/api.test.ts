import { describe, expect, it, vi } from "vitest";

import { API_ORIGIN, fetchProjectRuntimeEvents } from "@/lib/api";
import { mapWorkspaceFile, toPreviewKind, toPreviewableFile } from "./api";

describe("toPreviewKind", () => {
  it("classifies pdf, notebook, image, text, and unsupported files", () => {
    expect(toPreviewKind("paper.pdf")).toBe("pdf");
    expect(toPreviewKind("notes.ipynb")).toBe("notebook");
    expect(toPreviewKind("figure.png")).toBe("image");
    expect(toPreviewKind("report.md")).toBe("text");
    expect(toPreviewKind("archive.bin")).toBe("unsupported");
  });
});

describe("mapWorkspaceFile", () => {
  it("preserves backend preview_kind metadata", () => {
    const file = mapWorkspaceFile({
      name: "paper.pdf",
      path: "deliverables/paper.pdf",
      size: 123,
      ext: "pdf",
      preview_kind: "pdf",
    });

    expect(file.previewKind).toBe("pdf");
  });

  it("falls back to the derived preview kind for invalid backend values", () => {
    const file = mapWorkspaceFile({
      name: "paper.pdf",
      path: "deliverables/paper.pdf",
      size: 123,
      ext: "pdf",
      preview_kind: "bogus",
    });

    expect(file.previewKind).toBe("pdf");
  });
});

describe("toPreviewableFile", () => {
  it("preserves an absolute asset_url from the backend", () => {
    const file = toPreviewableFile("project-1", "deliverables/paper.pdf", {
      asset_url: "http://localhost:8000/api/projects/project-1/files/deliverables/paper.pdf/content",
      preview_kind: "pdf",
    });

    expect(file.assetUrl).toBe(
      "http://localhost:8000/api/projects/project-1/files/deliverables/paper.pdf/content"
    );
  });

  it("falls back to the derived preview kind for invalid backend values", () => {
    const file = toPreviewableFile("project-1", "deliverables/paper.pdf", {
      preview_kind: "bogus",
    });

    expect(file.previewKind).toBe("pdf");
  });

  it("joins a relative asset_url with the backend origin", () => {
    const file = toPreviewableFile("project-1", "deliverables/paper.pdf", {
      asset_url: "/api/projects/project-1/files/deliverables/paper.pdf/content",
      preview_kind: "pdf",
    });

    expect(file.assetUrl).toBe(
      `${API_ORIGIN}/api/projects/project-1/files/deliverables/paper.pdf/content`
    );
  });

  it("falls back to the derived file asset URL when asset_url is missing", () => {
    const file = toPreviewableFile("project-1", "deliverables/paper.pdf", {
      preview_kind: "pdf",
    });

    expect(file.assetUrl).toBe(
      `${API_ORIGIN}/api/projects/project-1/files/deliverables/paper.pdf/content`
    );
  });

  it("encodes special characters when deriving the asset URL", () => {
    const file = toPreviewableFile("project-1", "deliverables/my file #1?.pdf", {
      preview_kind: "pdf",
    });

    expect(file.assetUrl).toBe(
      `${API_ORIGIN}/api/projects/project-1/files/deliverables/my%20file%20%231%3F.pdf/content`
    );
  });
});

describe("runtime event API", () => {
  it("passes session_id when fetching project runtime events", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ events: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchProjectRuntimeEvents("project-1", "sess-1");

    expect(fetchMock).toHaveBeenCalledWith(
      `${API_ORIGIN}/api/projects/project-1/runtime-events?session_id=sess-1`,
      expect.objectContaining({ signal: expect.any(AbortSignal) })
    );

    vi.unstubAllGlobals();
  });
});
