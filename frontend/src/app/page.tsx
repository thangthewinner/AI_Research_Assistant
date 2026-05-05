"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { LeftSidebar } from "@/components/layout/LeftSidebar";
import { ResizableColumns } from "@/components/layout/ResizableColumns";
import { fileNameFromPath, loadPreviewableFile, loadWorkspaceFiles } from "@/components/workspace/api";
import { WorkspacePanel } from "@/components/workspace/WorkspacePanel";
import { WorkspaceTreePanel } from "@/components/workspace/WorkspaceTreePanel";
import type { PersistedRuntimeEvent, PreviewableFile, ReaderFileTab, RuntimeLogEntry, WorkspaceNode } from "@/components/workspace/model";
import { useWorkspaceState } from "@/components/workspace/useWorkspaceState";
import { fetchProjectRuntimeEvents } from "@/lib/api";

const DRAFT_PROJECT_KEY = "__draft__";

function projectKey(projectId: string | null) {
  return projectId ?? DRAFT_PROJECT_KEY;
}

function isRuntimeLogKind(value: unknown): value is RuntimeLogEntry["kind"] {
  return value === "analyze" || value === "operate" || value === "extract" || value === "fault" || value === "result";
}

function toRuntimeLogEntry(event: PersistedRuntimeEvent): RuntimeLogEntry | null {
  const metadata = event.metadata ?? {};
  if (metadata.type !== "log") {
    return null;
  }

  const kind = metadata.kind;
  const title = metadata.title;
  const detail = metadata.detail;
  const text = metadata.text;
  const timestamp = event.timestamp;

  if (
    !isRuntimeLogKind(kind) ||
    typeof title !== "string" ||
    typeof detail !== "string" ||
    typeof text !== "string" ||
    typeof timestamp !== "string"
  ) {
    return null;
  }

  const agent = typeof event.agent_name === "string" && event.agent_name.length > 0 ? event.agent_name : undefined;
  const step = typeof metadata.step === "string" && metadata.step.length > 0 ? metadata.step : undefined;
  const stepNumber = typeof metadata.step_number === "number" ? metadata.step_number : undefined;
  const totalSteps = typeof metadata.total_steps === "number" ? metadata.total_steps : undefined;

  const extraMetadata = Object.fromEntries(
    Object.entries(metadata).filter(
      ([key, value]) =>
        !["type", "kind", "title", "detail", "text", "step", "step_number", "total_steps"].includes(key) &&
        (typeof value === "string" || typeof value === "number" || typeof value === "boolean" || value === null)
    )
  );

  return {
    type: "log",
    kind,
    title,
    detail,
    text,
    timestamp,
    project_uuid: event.project_uuid,
    session_id: event.session_id,
    run_id: event.run_id,
    trace_id: event.trace_id,
    agent,
    step,
    step_number: stepNumber,
    total_steps: totalSteps,
    metadata: Object.keys(extraMetadata).length > 0 ? extraMetadata : undefined,
  };
}

function mergeRuntimeLogs(existing: RuntimeLogEntry[], incoming: RuntimeLogEntry[]) {
  const merged: RuntimeLogEntry[] = [];
  const seen = new Set<string>();

  for (const entry of [...existing, ...incoming]) {
    const key = JSON.stringify([
      entry.timestamp,
      entry.project_uuid ?? null,
      entry.session_id ?? null,
      entry.run_id ?? null,
      entry.trace_id ?? null,
      entry.kind,
      entry.title,
      entry.detail,
      entry.text,
      entry.agent ?? null,
      entry.step ?? null,
      entry.step_number ?? null,
      entry.total_steps ?? null,
      entry.metadata ?? null,
    ]);

    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    merged.push(entry);
  }

  return merged;
}

export default function Home() {
  const [activeProject, setActiveProject] = useState<string | null>(null);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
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
  const runtimeEventsRequestIdRef = useRef(0);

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
      setActiveSessionId(null);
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
    if (!activeProject) {
      return;
    }

    const requestId = ++runtimeEventsRequestIdRef.current;
    fetchProjectRuntimeEvents(activeProject, activeSessionId ?? undefined)
      .then(({ events }) => {
        if (runtimeEventsRequestIdRef.current !== requestId) {
          return;
        }

        const hydratedLogs = events
          .map((event) => toRuntimeLogEntry(event as PersistedRuntimeEvent))
          .filter((event): event is RuntimeLogEntry => event !== null);

        setLogsByProject((prev) => ({
          ...prev,
          [activeProject]: mergeRuntimeLogs(prev[activeProject] ?? [], hydratedLogs),
        }));
      })
      .catch(() => {
        if (runtimeEventsRequestIdRef.current !== requestId) {
          return;
        }
      });
  }, [activeProject, activeSessionId]);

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

  const handleMessageSent = useCallback((sessionId: string) => {
    setActiveSessionId(sessionId);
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
