"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { LeftSidebar } from "@/components/layout/LeftSidebar";
import { ResizableColumns } from "@/components/layout/ResizableColumns";
import { fileNameFromPath, loadPreviewableFile, loadWorkspaceFiles } from "@/components/workspace/api";
import { WorkspacePanel } from "@/components/workspace/WorkspacePanel";
import { WorkspaceTreePanel } from "@/components/workspace/WorkspaceTreePanel";
import type { PreviewableFile, ReaderFileTab, RuntimeLogEntry, WorkspaceNode } from "@/components/workspace/model";
import { useWorkspaceState } from "@/components/workspace/useWorkspaceState";

const DRAFT_PROJECT_KEY = "__draft__";

function projectKey(projectId: string | null) {
  return projectId ?? DRAFT_PROJECT_KEY;
}

export default function Home() {
  const [activeProject, setActiveProject] = useState<string | null>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [logsByProject, setLogsByProject] = useState<Record<string, RuntimeLogEntry[]>>({});
  const [filesByProject, setFilesByProject] = useState<Record<string, WorkspaceNode[]>>({});
  const [previewFilesByProject, setPreviewFilesByProject] = useState<Record<string, Record<string, PreviewableFile>>>({});
  const [sessionsCollapsed, setSessionsCollapsed] = useState(false);
  const [chatWidth, setChatWidth] = useState(1.2);
  const [readerWidth, setReaderWidth] = useState(1.1);
  const [workspaceWidth, setWorkspaceWidth] = useState(0.9);
  const { state, openFile, activateTab, closeTab, selectNode, reset } = useWorkspaceState();
  const workspaceRequestIdRef = useRef(0);
  const previewRequestIdRef = useRef(0);

  const activeProjectKey = projectKey(activeProject);
  const activeFileTab = state.tabs.find(
    (tab): tab is ReaderFileTab => tab.id === state.activeTabId && tab.kind === "file"
  );
  const activePath = activeFileTab?.path ?? null;
  const files = activeProject ? filesByProject[activeProject] ?? [] : [];
  const logs = logsByProject[activeProjectKey] ?? [];

  const appendLog = useCallback((targetProjectKey: string, entry: RuntimeLogEntry) => {
    setLogsByProject((prev) => ({
      ...prev,
      [targetProjectKey]: [...(prev[targetProjectKey] ?? []), entry],
    }));
  }, []);

  const clearLogs = useCallback((targetProjectKey: string) => {
    setLogsByProject((prev) => ({
      ...prev,
      [targetProjectKey]: [],
    }));
  }, []);

  const handleSelectProject = useCallback(
    (projectUuid: string | null) => {
      setActiveProject(projectUuid);
      reset();
    },
    [reset]
  );

  useEffect(() => {
    if (!activeProject) {
      return;
    }

    const requestId = ++workspaceRequestIdRef.current;
    loadWorkspaceFiles(activeProject)
      .then((nextFiles) => {
        if (workspaceRequestIdRef.current !== requestId) {
          return;
        }
        setFilesByProject((prev) => ({
          ...prev,
          [activeProject]: nextFiles,
        }));
      })
      .catch(() => {
        if (workspaceRequestIdRef.current !== requestId) {
          return;
        }
        setFilesByProject((prev) => ({
          ...prev,
          [activeProject]: [],
        }));
      });
  }, [activeProject, projectRefresh]);

  useEffect(() => {
    if (!activeProject || !activePath) {
      return;
    }

    const requestId = ++previewRequestIdRef.current;
    loadPreviewableFile(activeProject, activePath)
      .then((previewFile) => {
        if (previewRequestIdRef.current !== requestId) {
          return;
        }
        setPreviewFilesByProject((prev) => ({
          ...prev,
          [activeProject]: {
            ...(prev[activeProject] ?? {}),
            [activePath]: previewFile,
          },
        }));
      })
      .catch(() => {
        if (previewRequestIdRef.current !== requestId) {
          return;
        }
        setPreviewFilesByProject((prev) => ({
          ...prev,
          [activeProject]: {
            ...(prev[activeProject] ?? {}),
            [activePath]: {
              path: activePath,
              name: fileNameFromPath(activePath),
              previewKind: "unsupported",
              content: "",
              assetUrl: "",
            },
          },
        }));
      });
  }, [activeProject, activePath]);

  const visiblePreviewFile = useMemo(() => {
    if (!activeProject || !activePath) {
      return null;
    }

    return previewFilesByProject[activeProject]?.[activePath] ?? null;
  }, [activePath, activeProject, previewFilesByProject]);

  const handleOpen = (path: string) => {
    const matched = files.find((file) => file.path === path);
    if (!matched) return;
    openFile({
      id: `file:${matched.path}`,
      kind: "file",
      path: matched.path,
      name: matched.name,
      previewKind: matched.previewKind ?? "unsupported",
    });
  };

  const handleMessageSent = useCallback(() => {
    setProjectRefresh((prev) => prev + 1);
  }, []);

  const handleResize = useCallback(
    (nextWidths: { chatWidth: number; readerWidth: number; workspaceWidth: number }) => {
      setChatWidth(nextWidths.chatWidth);
      setReaderWidth(nextWidths.readerWidth);
      setWorkspaceWidth(nextWidths.workspaceWidth);
    },
    []
  );

  return (
    <div
      className="grid h-full w-full bg-slate-50"
      style={{ gridTemplateColumns: sessionsCollapsed ? "4rem minmax(0,1fr)" : "18rem minmax(0,1fr)" }}
    >
      <aside className="min-h-0 border-r border-slate-200 bg-white">
        <LeftSidebar
          activeProject={activeProject}
          onSelectProject={(uuid) => handleSelectProject(uuid || null)}
          refresh={projectRefresh}
          collapsed={sessionsCollapsed}
          onToggleCollapsed={() => setSessionsCollapsed((prev) => !prev)}
        />
      </aside>

      <ResizableColumns
        chatWidth={chatWidth}
        readerWidth={readerWidth}
        workspaceWidth={workspaceWidth}
        onResize={handleResize}
      >
        <main className="min-w-0 min-h-0 border-r border-slate-200 bg-white">
          <ChatPanel
            activeProject={activeProject}
            onSelectProject={handleSelectProject}
            onProjectCreated={() => setProjectRefresh((prev) => prev + 1)}
            onLog={appendLog}
            onClearLogs={clearLogs}
            onOpenAttachment={handleOpen}
            onMessageSent={handleMessageSent}
          />
        </main>

        <section className="min-w-0 min-h-0 h-full p-4 flex flex-col">
          <WorkspacePanel
            tabs={state.tabs}
            activeTabId={state.activeTabId}
            previewFile={visiblePreviewFile}
            logs={logs}
            onActivateTab={activateTab}
            onCloseTab={closeTab}
          />
        </section>

        <section className="min-w-0 min-h-0 h-full p-4 flex flex-col">
          <WorkspaceTreePanel
            files={files}
            selectedPath={state.selectedPath}
            activePath={activePath}
            onSelect={selectNode}
            onOpen={handleOpen}
          />
        </section>
      </ResizableColumns>
    </div>
  );
}
