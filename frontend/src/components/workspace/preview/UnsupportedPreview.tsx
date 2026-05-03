interface UnsupportedPreviewProps {
  path: string;
}

export function UnsupportedPreview({ path }: UnsupportedPreviewProps) {
  return <div className="text-sm text-slate-500">Preview is not available for {path}.</div>;
}
