"use client";

import { useState, useCallback } from "react";
import { LeftSidebar } from "@/components/layout/LeftSidebar";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { RightPanel } from "@/components/layout/RightPanel";

export default function Home() {
  const [activeProject, setActiveProject] = useState<string | null>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [logs, setLogs] = useState<string[]>([]);

  const appendLog = useCallback((text: string) => {
    setLogs((prev) => [...prev, text]);
  }, []);

  const clearLogs = useCallback(() => {
    setLogs([]);
  }, []);

  return (
    <div className="flex h-full w-full">
      <aside className="w-72 border-r border-slate-200 bg-white flex flex-col shrink-0">
        <LeftSidebar
          activeProject={activeProject}
          onSelectProject={setActiveProject}
          refresh={projectRefresh}
        />
      </aside>

      <main className="flex-1 flex flex-col min-w-0">
        <ChatPanel
          activeProject={activeProject}
          onSelectProject={setActiveProject}
          onProjectCreated={() => setProjectRefresh((p) => p + 1)}
          onLog={appendLog}
          onClearLogs={clearLogs}
        />
      </main>

      <aside className="w-80 border-l border-slate-200 bg-white flex flex-col shrink-0">
        <RightPanel activeProject={activeProject} logs={logs} />
      </aside>
    </div>
  );
}
