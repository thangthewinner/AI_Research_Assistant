import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { OpenFileTabs } from "./OpenFileTabs";
import { ReaderPane } from "./ReaderPane";
import type { PreviewableFile, ReaderTab, RuntimeLogEntry } from "./model";

const tabs: ReaderTab[] = [
  { id: "log", kind: "log", name: "Log" },
  ...Array.from({ length: 8 }, (_, index) => ({
    id: `file:deliverables/file-${index}.md` as const,
    kind: "file" as const,
    path: `deliverables/file-${index}.md`,
    name: `file-${index}.md`,
    previewKind: "text" as const,
  })),
];

const logs: RuntimeLogEntry[] = [
  {
    type: "log",
    kind: "analyze",
    title: "Parsed request intent",
    detail: "The system identified the request type and selected the execution path.",
    text: "Parsed request intent — The system identified the request type and selected the execution path.",
    timestamp: "2026-05-01T00:00:00Z",
    agent: "deep_survey",
    step: "parse_intent",
    step_number: 1,
    total_steps: 4,
  },
];

const pdfFile: PreviewableFile = {
  path: "deliverables/paper.pdf",
  name: "paper.pdf",
  previewKind: "pdf",
  content: "",
  assetUrl: "http://localhost:8000/api/projects/project-1/files/deliverables/paper.pdf/content",
};

describe("OpenFileTabs", () => {
  it("renders Log first and keeps every tab in a horizontally scrollable row", () => {
    const { container } = render(
      <OpenFileTabs tabs={tabs} activeTabId="log" onActivate={() => {}} onClose={() => {}} />
    );

    expect(screen.getAllByRole("button", { name: "Log" })[0]).toBeInTheDocument();
    expect(container.firstChild).toHaveClass("overflow-x-auto");
    expect(container.firstChild).toHaveClass("whitespace-nowrap");
    expect(container.firstChild).not.toHaveClass("flex-wrap");
  });
});

describe("ReaderPane", () => {
  it("renders structured runtime log entries with kind badges", () => {
    render(
      <ReaderPane
        tabs={[{ id: "log", kind: "log", name: "Log" }]}
        activeTabId="log"
        previewFile={null}
        logs={logs}
        onActivateTab={() => {}}
        onCloseTab={() => {}}
      />
    );

    expect(screen.getByText("Parsed request intent")).toBeInTheDocument();
    expect(screen.getByText("The system identified the request type and selected the execution path.")).toBeInTheDocument();
    expect(screen.getByText("analyze")).toBeInTheDocument();
    expect(screen.getByText("Step 1/4")).toBeInTheDocument();
  });

  it("lets PDF previews fill the available reader area", () => {
    render(
      <ReaderPane
        tabs={[tabs[1]]}
        activeTabId={tabs[1].id}
        previewFile={pdfFile}
        logs={logs}
        onActivateTab={() => {}}
        onCloseTab={() => {}}
      />
    );

    const iframe = screen.getByTitle(/pdf preview/i);
    expect(iframe).toHaveClass("h-full");
    expect(iframe).toHaveClass("w-full");

    const previewFrame = iframe.parentElement;
    expect(previewFrame).toHaveClass("h-full");
    expect(previewFrame).toHaveClass("overflow-hidden");
  });
});

