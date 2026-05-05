export type PreviewKind = "text" | "pdf" | "image" | "notebook" | "unsupported";

export type RuntimeLogKind = "analyze" | "operate" | "extract" | "fault" | "result";

export interface RuntimeLogEntry {
  type: "log";
  kind: RuntimeLogKind;
  title: string;
  detail: string;
  text: string;
  timestamp: string;
  project_uuid?: string;
  session_id?: string;
  run_id?: string;
  trace_id?: string;
  agent?: string;
  step?: string;
  step_number?: number;
  total_steps?: number;
  metadata?: Record<string, string | number | boolean | null>;
}

export interface PersistedRuntimeEvent {
  project_uuid: string;
  session_id: string;
  run_id: string;
  trace_id: string;
  timestamp: string;
  event_type: string;
  agent_name: string;
  status: string;
  metadata: Record<string, unknown>;
}

export interface WorkspaceNode {
  name: string;
  path: string;
  size: number;
  ext: string;
  previewKind?: PreviewKind;
}

export interface WorkspaceFolderTreeNode {
  id: `folder:${string}`;
  kind: "folder";
  name: string;
  path: string;
  children: WorkspaceTreeNode[];
}

export interface WorkspaceFileTreeNode {
  id: `file:${string}`;
  kind: "file";
  name: string;
  path: string;
  ext: string;
}

export type WorkspaceTreeNode = WorkspaceFolderTreeNode | WorkspaceFileTreeNode;

export interface ReaderLogTab {
  id: "log";
  kind: "log";
  name: "Log";
}

export interface ReaderFileTab {
  id: `file:${string}`;
  kind: "file";
  path: string;
  name: string;
  previewKind: PreviewKind;
}

export type ReaderTab = ReaderLogTab | ReaderFileTab;

export interface PreviewableFile {
  path: string;
  name: string;
  previewKind: PreviewKind;
  content: string;
  assetUrl: string;
}
