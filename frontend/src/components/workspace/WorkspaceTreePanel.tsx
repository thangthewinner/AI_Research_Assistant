import { useMemo, useState } from "react";
import type { WorkspaceNode } from "./model";
import { WorkspaceNavigator } from "./WorkspaceNavigator";
import { buildWorkspaceTree } from "./tree";

interface WorkspaceTreePanelProps {
  files: WorkspaceNode[];
  selectedPath: string | null;
  activePath: string | null;
  onSelect: (path: string) => void;
  onOpen: (path: string) => void;
}

export function WorkspaceTreePanel({
  files,
  selectedPath,
  activePath,
  onSelect,
  onOpen,
}: WorkspaceTreePanelProps) {
  const tree = useMemo(() => buildWorkspaceTree(files), [files]);
  const [expandedFolders, setExpandedFolders] = useState<Record<string, boolean>>({});

  const toggleFolder = (path: string) => {
    setExpandedFolders((prev) => ({
      ...prev,
      [path]: !(prev[path] ?? true),
    }));
  };

  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-4">
      <h3 className="text-sm font-medium text-slate-700">Workspace</h3>
      <WorkspaceNavigator
        nodes={tree}
        expandedFolders={expandedFolders}
        selectedPath={selectedPath}
        activePath={activePath}
        onToggleFolder={toggleFolder}
        onSelect={onSelect}
        onOpen={onOpen}
      />
    </div>
  );
}
