import { useCallback, useMemo, useReducer } from "react";
import type { ReaderFileTab, ReaderLogTab, ReaderTab } from "./model";

const LOG_TAB: ReaderLogTab = { id: "log", kind: "log", name: "Log" };

export interface WorkspaceState {
  tabs: ReaderTab[];
  activeTabId: string | null;
  selectedPath: string | null;
}

export const initialWorkspaceState: WorkspaceState = {
  tabs: [LOG_TAB],
  activeTabId: LOG_TAB.id,
  selectedPath: null,
};

type WorkspaceAction =
  | { type: "select-node"; path: string }
  | { type: "open-file"; tab: ReaderFileTab }
  | { type: "activate-tab"; tabId: string }
  | { type: "close-tab"; tabId: string }
  | { type: "reset" };

export function reduceWorkspaceState(state: WorkspaceState, action: WorkspaceAction): WorkspaceState {
  switch (action.type) {
    case "select-node":
      return { ...state, selectedPath: action.path };

    case "open-file": {
      const existing = state.tabs.find((tab) => tab.id === action.tab.id);
      const tabs = existing ? state.tabs : [...state.tabs, action.tab];
      return {
        ...state,
        tabs,
        activeTabId: action.tab.id,
        selectedPath: action.tab.path,
      };
    }

    case "activate-tab": {
      const activeTab = state.tabs.find((tab) => tab.id === action.tabId);
      return {
        ...state,
        activeTabId: action.tabId,
        selectedPath: activeTab?.kind === "file" ? activeTab.path : state.selectedPath,
      };
    }

    case "close-tab": {
      if (action.tabId === LOG_TAB.id) {
        return state;
      }

      const tabs = state.tabs.filter((tab) => tab.id !== action.tabId);
      const activeTabId =
        state.activeTabId === action.tabId ? tabs.at(-1)?.id ?? LOG_TAB.id : state.activeTabId;

      return {
        ...state,
        tabs,
        activeTabId,
        selectedPath: selectedPathForActiveTab(tabs, activeTabId, state.selectedPath),
      };
    }

    case "reset":
      return initialWorkspaceState;
  }
}

function selectedPathForActiveTab(
  tabs: ReaderTab[],
  activeTabId: string | null,
  fallback: string | null
) {
  const activeTab = tabs.find((tab) => tab.id === activeTabId);
  return activeTab?.kind === "file" ? activeTab.path : fallback;
}

export function useWorkspaceState() {
  const [state, dispatch] = useReducer(reduceWorkspaceState, initialWorkspaceState);

  const selectNode = useCallback((path: string) => dispatch({ type: "select-node", path }), []);
  const openFile = useCallback((tab: ReaderFileTab) => dispatch({ type: "open-file", tab }), []);
  const activateTab = useCallback((tabId: string) => dispatch({ type: "activate-tab", tabId }), []);
  const closeTab = useCallback((tabId: string) => dispatch({ type: "close-tab", tabId }), []);
  const reset = useCallback(() => dispatch({ type: "reset" }), []);

  return useMemo(
    () => ({
      state,
      selectNode,
      openFile,
      activateTab,
      closeTab,
      reset,
    }),
    [activateTab, closeTab, openFile, reset, selectNode, state]
  );
}
