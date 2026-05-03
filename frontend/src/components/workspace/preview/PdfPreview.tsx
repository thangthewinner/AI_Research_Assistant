interface PdfPreviewProps {
  path: string;
  assetUrl: string;
}

export function PdfPreview({ path, assetUrl }: PdfPreviewProps) {
  return (
    <iframe
      title={`PDF preview: ${path.split("/").pop() ?? path}`}
      src={assetUrl}
      className="h-full w-full rounded border border-slate-200 bg-white"
    />
  );
}
