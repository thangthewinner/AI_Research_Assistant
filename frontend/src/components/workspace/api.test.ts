import { describe, expect, it } from "vitest";
import { toPreviewKind, toPreviewableFile } from "./api";

describe("toPreviewKind", () => {
  it("classifies pdf, notebook, image, text, and unsupported files", () => {
    expect(toPreviewKind("paper.pdf")).toBe("pdf");
    expect(toPreviewKind("notes.ipynb")).toBe("notebook");
    expect(toPreviewKind("figure.png")).toBe("image");
    expect(toPreviewKind("report.md")).toBe("text");
    expect(toPreviewKind("archive.bin")).toBe("unsupported");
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

  it("joins a relative asset_url with the backend origin", () => {
    const file = toPreviewableFile("project-1", "deliverables/paper.pdf", {
      asset_url: "/api/projects/project-1/files/deliverables/paper.pdf/content",
      preview_kind: "pdf",
    });

    expect(file.assetUrl).toBe(
      "http://localhost:8000/api/projects/project-1/files/deliverables/paper.pdf/content"
    );
  });

  it("falls back to the derived file asset URL when asset_url is missing", () => {
    const file = toPreviewableFile("project-1", "deliverables/paper.pdf", {
      preview_kind: "pdf",
    });

    expect(file.assetUrl).toBe(
      "http://localhost:8000/api/projects/project-1/files/deliverables/paper.pdf/content"
    );
  });
});
