import { API_ORIGIN, fetchFile, fetchFiles, fileAssetUrl } from "@/lib/api";
import type { PreviewKind, PreviewableFile, WorkspaceNode } from "./model";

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

interface WorkspaceFileDto {
  name: string;
  path: string;
  size: number;
  ext: string;
  preview_kind?: string;
}

interface PreviewableFileDto {
  path?: string;
  name?: string;
  preview_kind?: string;
  content?: string;
  asset_url?: string;
}

export function fileNameFromPath(path: string) {
  return path.split("/").pop() ?? path;
}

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

function normalizePreviewKind(value: string | undefined, path: string): PreviewKind {
  switch (value) {
    case "text":
    case "pdf":
    case "image":
    case "notebook":
    case "unsupported":
      return value;
    default:
      return toPreviewKind(path);
  }
}

export function mapWorkspaceFile(file: WorkspaceFileDto): WorkspaceNode {
  return {
    name: file.name,
    path: file.path,
    size: file.size,
    ext: file.ext,
    previewKind: normalizePreviewKind(file.preview_kind, file.path),
  };
}

export function toPreviewableFile(
  projectUuid: string,
  path: string,
  data: PreviewableFileDto
): PreviewableFile {
  const resolvedPath = data.path ?? path;
  return {
    path: resolvedPath,
    name: data.name ?? fileNameFromPath(resolvedPath),
    previewKind: normalizePreviewKind(data.preview_kind, resolvedPath),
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
