export type PreviewKind = "text" | "pdf" | "image" | "notebook" | "unsupported";

export interface WorkspaceNode {
  name: string;
  path: string;
  size: number;
  ext: string;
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
