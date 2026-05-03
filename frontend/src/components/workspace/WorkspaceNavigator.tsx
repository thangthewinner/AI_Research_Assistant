import { ChevronDown, ChevronRight, FileText, Folder } from "lucide-react";
import type { WorkspaceTreeNode } from "./model";

interface WorkspaceNavigatorProps {
  nodes: WorkspaceTreeNode[];
  expandedFolders: Record<string, boolean>;
  selectedPath: string | null;
  activePath: string | null;
  onToggleFolder: (path: string) => void;
  onSelect: (path: string) => void;
  onOpen: (path: string) => void;
}

interface TreeNodeRowProps extends WorkspaceNavigatorProps {
  node: WorkspaceTreeNode;
  depth: number;
}

function TreeNodeRow({
  node,
  depth,
  expandedFolders,
  selectedPath,
  activePath,
  onToggleFolder,
  onSelect,
  onOpen,
}: TreeNodeRowProps) {
  const paddingLeft = `${depth * 16}px`;

  if (node.kind === "folder") {
    const expanded = expandedFolders[node.path] ?? true;

    return (
      <div>
        <button
          type="button"
          role="treeitem"
          aria-label={node.name}
          aria-selected={selectedPath === node.path}
          aria-expanded={expanded}
          onClick={() => {
            onSelect(node.path);
            onToggleFolder(node.path);
          }}
          className={`flex w-full items-center gap-2 rounded px-2 py-1 text-left text-sm ${
            selectedPath === node.path ? "bg-slate-100 text-slate-900" : "hover:bg-slate-50"
          }`}
          style={{ paddingLeft }}
        >
          {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
          <Folder className="h-4 w-4 text-slate-500" />
          <span className="truncate">{node.name}</span>
        </button>
        {expanded && (
          <div role="group">
            {node.children.map((child) => (
              <TreeNodeRow
                key={child.id}
                node={child}
                depth={depth + 1}
                nodes={[]}
                expandedFolders={expandedFolders}
                selectedPath={selectedPath}
                activePath={activePath}
                onToggleFolder={onToggleFolder}
                onSelect={onSelect}
                onOpen={onOpen}
              />
            ))}
          </div>
        )}
      </div>
    );
  }

  const isSelected = selectedPath === node.path;
  const isActive = activePath === node.path;

  return (
    <button
      type="button"
      role="treeitem"
      aria-label={node.name}
      aria-selected={isSelected}
      data-state={isActive ? "active" : isSelected ? "selected" : "idle"}
      onClick={() => onSelect(node.path)}
      onDoubleClick={() => onOpen(node.path)}
      className={`flex w-full items-center gap-2 rounded border px-2 py-1 text-left text-sm ${
        isActive
          ? "border-indigo-200 bg-indigo-50"
          : isSelected
            ? "border-slate-300 bg-slate-100"
            : "border-transparent hover:bg-slate-50"
      }`}
      style={{ paddingLeft }}
      title={node.path}
    >
      <FileText className="h-4 w-4 text-slate-500" />
      <span className="truncate">{node.name}</span>
    </button>
  );
}

export function WorkspaceNavigator({
  nodes,
  expandedFolders,
  selectedPath,
  activePath,
  onToggleFolder,
  onSelect,
  onOpen,
}: WorkspaceNavigatorProps) {
  if (nodes.length === 0) {
    return <div className="mt-2 text-sm text-slate-500">No files yet.</div>;
  }

  return (
    <div className="mt-2 flex flex-col gap-1 overflow-auto" role="tree">
      {nodes.map((node) => (
        <TreeNodeRow
          key={node.id}
          node={node}
          depth={0}
          nodes={nodes}
          expandedFolders={expandedFolders}
          selectedPath={selectedPath}
          activePath={activePath}
          onToggleFolder={onToggleFolder}
          onSelect={onSelect}
          onOpen={onOpen}
        />
      ))}
    </div>
  );
}
