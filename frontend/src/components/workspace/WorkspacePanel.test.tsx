import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { OpenFileTabs } from "./OpenFileTabs";
import type { ReaderTab } from "./model";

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

