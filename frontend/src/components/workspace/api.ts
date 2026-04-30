import { fetchFile, fetchFiles, fileAssetUrl } from "@/lib/api";
import type { PreviewKind, PreviewableFile, WorkspaceNode } from "./model";

const API_ORIGIN = "http://localhost:8000";

const TEXT_EXTENSIONS = new Set([
  ".txt",
  ".md",
  ".json",
  ".tex",
  ".bib",
  ".csv",
  ".py",
  ".ts",
  ".tsx",
  ".js",
  ".yaml",
  ".yml",
  ".log",
]);

const IMAGE_EXTENSIONS = new Set([".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"]);

function normalizeAssetUrl(projectUuid: string, path: string, assetUrl?: string) {
  if (!assetUrl) {
    return fileAssetUrl(projectUuid, path);
  }

  if (/^https?:\/\//i.test(assetUrl)) {
    return assetUrl;
  }

  return new URL(assetUrl, API_ORIGIN).toString();
}

export function toPreviewKind(path: string): PreviewKind {
  const dot = path.lastIndexOf(".");
  const ext = dot >= 0 ? path.slice(dot).toLowerCase() : "";

  if (ext === ".pdf") return "pdf";
  if (ext === ".ipynb") return "notebook";
  if (IMAGE_EXTENSIONS.has(ext)) return "image";
  if (TEXT_EXTENSIONS.has(ext)) return "text";
  return "unsupported";
}

export function mapWorkspaceFile(file: {
  name: string;
  path: string;
  size: number;
  ext: string;
}): WorkspaceNode {
  return {
    name: file.name,
    path: file.path,
    size: file.size,
    ext: file.ext,
  };
}

export function toPreviewableFile(
  projectUuid: string,
  path: string,
  data: {
    path?: string;
    name?: string;
    preview_kind?: string;
    content?: string;
    asset_url?: string;
  }
): PreviewableFile {
  const resolvedPath = data.path ?? path;
  return {
    path: resolvedPath,
    name: data.name ?? resolvedPath.split("/").pop() ?? resolvedPath,
    previewKind: (data.preview_kind as PreviewKind | undefined) ?? toPreviewKind(resolvedPath),
    content: data.content ?? "",
    assetUrl: normalizeAssetUrl(projectUuid, resolvedPath, data.asset_url),
  };
}

export async function loadWorkspaceFiles(projectUuid: string): Promise<WorkspaceNode[]> {
  const data = await fetchFiles(projectUuid);
  return (data.files ?? []).map(mapWorkspaceFile);
}

export async function loadPreviewableFile(projectUuid: string, path: string): Promise<PreviewableFile> {
  const data = await fetchFile(projectUuid, path);
  return toPreviewableFile(projectUuid, path, data);
}
