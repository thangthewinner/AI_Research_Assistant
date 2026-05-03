import type { WorkspaceFolderTreeNode, WorkspaceNode, WorkspaceTreeNode } from "./model";

interface MutableFolderNode {
  id: `folder:${string}`;
  kind: "folder";
  name: string;
  path: string;
  folders: Map<string, MutableFolderNode>;
  files: WorkspaceTreeNode[];
}

function createFolder(path: string, name: string): MutableFolderNode {
  return {
    id: `folder:${path}`,
    kind: "folder",
    name,
    path,
    folders: new Map(),
    files: [],
  };
}

function finalizeFolder(folder: MutableFolderNode): WorkspaceFolderTreeNode {
  const folderChildren = Array.from(folder.folders.values())
    .sort((a, b) => a.name.localeCompare(b.name))
    .map(finalizeFolder);

  const fileChildren = [...folder.files].sort((a, b) => a.name.localeCompare(b.name));

  return {
    id: folder.id,
    kind: "folder",
    name: folder.name,
    path: folder.path,
    children: [...folderChildren, ...fileChildren],
  };
}

export function buildWorkspaceTree(files: WorkspaceNode[]): WorkspaceTreeNode[] {
  const root = createFolder("", "root");
  const rootFiles: WorkspaceTreeNode[] = [];

  for (const file of files) {
    const segments = file.path.split("/");

    if (segments.length === 1) {
      rootFiles.push({
        id: `file:${file.path}`,
        kind: "file",
        name: file.name,
        path: file.path,
        ext: file.ext,
      });
      continue;
    }

    let current = root;

    for (const [index, segment] of segments.entries()) {
      const path = segments.slice(0, index + 1).join("/");
      const isFile = index === segments.length - 1;

      if (isFile) {
        current.files.push({
          id: `file:${file.path}`,
          kind: "file",
          name: file.name,
          path: file.path,
          ext: file.ext,
        });
        continue;
      }

      const existing = current.folders.get(segment);
      if (existing) {
        current = existing;
        continue;
      }

      const nextFolder = createFolder(path, segment);
      current.folders.set(segment, nextFolder);
      current = nextFolder;
    }
  }

  const folders = Array.from(root.folders.values())
    .sort((a, b) => a.name.localeCompare(b.name))
    .map(finalizeFolder);
  const filesSorted = [...rootFiles].sort((a, b) => a.name.localeCompare(b.name));

  return [...folders, ...filesSorted];
}
