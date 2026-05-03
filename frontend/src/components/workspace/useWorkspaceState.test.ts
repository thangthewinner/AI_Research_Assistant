import { describe, expect, it } from "vitest";
import { initialWorkspaceState, reduceWorkspaceState } from "./useWorkspaceState";
import type { ReaderFileTab } from "./model";

const summaryTab: ReaderFileTab = {
  id: "file:deliverables/SUMMARY.md",
  kind: "file",
  path: "deliverables/SUMMARY.md",
  name: "SUMMARY.md",
  previewKind: "text",
};

describe("reduceWorkspaceState", () => {
  it("starts with Log as the active default tab", () => {
    expect(initialWorkspaceState.tabs).toEqual([{ id: "log", kind: "log", name: "Log" }]);
    expect(initialWorkspaceState.activeTabId).toBe("log");
    expect(initialWorkspaceState.selectedPath).toBeNull();
  });

  it("opens a file tab without removing the Log tab", () => {
    const next = reduceWorkspaceState(initialWorkspaceState, {
      type: "open-file",
      tab: summaryTab,
    });

    expect(next.tabs).toEqual([{ id: "log", kind: "log", name: "Log" }, summaryTab]);
    expect(next.activeTabId).toBe(summaryTab.id);
    expect(next.selectedPath).toBe(summaryTab.path);
  });

  it("reactivates an existing file tab without duplication", () => {
    const opened = reduceWorkspaceState(initialWorkspaceState, {
      type: "open-file",
      tab: summaryTab,
    });

    const reopened = reduceWorkspaceState(opened, {
      type: "open-file",
      tab: summaryTab,
    });

    expect(reopened.tabs).toHaveLength(2);
    expect(reopened.activeTabId).toBe(summaryTab.id);
  });

  it("falls back to Log when the active file tab is closed", () => {
    const opened = reduceWorkspaceState(initialWorkspaceState, {
      type: "open-file",
      tab: summaryTab,
    });

    const closed = reduceWorkspaceState(opened, {
      type: "close-tab",
      tabId: summaryTab.id,
    });

    expect(closed.tabs).toEqual([{ id: "log", kind: "log", name: "Log" }]);
    expect(closed.activeTabId).toBe("log");
    expect(closed.selectedPath).toBe(summaryTab.path);
  });

  it("resets reader state when the session changes", () => {
    const opened = reduceWorkspaceState(initialWorkspaceState, {
      type: "open-file",
      tab: summaryTab,
    });

    const reset = reduceWorkspaceState(opened, { type: "reset" });

    expect(reset).toEqual(initialWorkspaceState);
  });
});
