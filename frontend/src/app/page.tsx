"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { LeftSidebar } from "@/components/layout/LeftSidebar";
import { ResizableColumns } from "@/components/layout/ResizableColumns";
import { fileNameFromPath, loadPreviewableFile, loadWorkspaceFiles } from "@/components/workspace/api";
import { WorkspacePanel } from "@/components/workspace/WorkspacePanel";
import { WorkspaceTreePanel } from "@/components/workspace/WorkspaceTreePanel";
import type { PreviewableFile, ReaderFileTab, RuntimeLogEntry, WorkspaceNode } from "@/components/workspace/model";
import { useWorkspaceState } from "@/components/workspace/useWorkspaceState";

export default function Home() {
  const [activeProject, setActiveProject] = useState<string | null>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [logs, setLogs] = useState<RuntimeLogEntry[]>([]);
  const [files, setFiles] = useState<WorkspaceNode[]>([]);
  const [previewFile, setPreviewFile] = useState<PreviewableFile | null>(null);
  const [sessionsCollapsed, setSessionsCollapsed] = useState(false);
  const [chatWidth, setChatWidth] = useState(1.2);
  const [readerWidth, setReaderWidth] = useState(1.1);
  const [workspaceWidth, setWorkspaceWidth] = useState(0.9);
  const { state, openFile, activateTab, closeTab, selectNode, reset } = useWorkspaceState();

  const activeFileTab = state.tabs.find(
    (tab): tab is ReaderFileTab => tab.id === state.activeTabId && tab.kind === "file"
  );
  const activePath = activeFileTab?.path ?? null;

  const appendLog = useCallback((entry: RuntimeLogEntry) => {
    setLogs((prev) => [...prev, entry]);
  }, []);

  const clearLogs = useCallback(() => {
    setLogs([]);
  }, []);

  const handleSelectProject = useCallback(
    (projectUuid: string | null) => {
      setActiveProject(projectUuid);
      setFiles([]);
      setPreviewFile(null);
      reset();
    },
    [reset]
  );

  useEffect(() => {
    if (!activeProject) {
      return;
    }

    loadWorkspaceFiles(activeProject)
      .then(setFiles)
      .catch(() => setFiles([]));
  }, [activeProject, projectRefresh]);

  useEffect(() => {
    if (!activeProject || !activePath) {
      return;
    }

    loadPreviewableFile(activeProject, activePath)
      .then(setPreviewFile)
      .catch(() => {
        setPreviewFile({
          path: activePath,
          name: fileNameFromPath(activePath),
          previewKind: "unsupported",
          content: "",
          assetUrl: "",
        });
      });
  }, [activeProject, activePath]);

  const visiblePreviewFile = useMemo(() => {
    if (!activeProject || !activePath) {
      return null;
    }

    return previewFile;
  }, [activePath, activeProject, previewFile]);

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
            files={activeProject ? files : []}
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
