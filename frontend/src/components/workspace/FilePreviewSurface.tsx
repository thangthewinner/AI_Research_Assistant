import type { PreviewableFile } from "./model";
import { ImagePreview } from "./preview/ImagePreview";
import { NotebookPreview } from "./preview/NotebookPreview";
import { PdfPreview } from "./preview/PdfPreview";
import { TextPreview } from "./preview/TextPreview";
import { UnsupportedPreview } from "./preview/UnsupportedPreview";

interface FilePreviewSurfaceProps {
  file: PreviewableFile | null;
}

export function FilePreviewSurface({ file }: FilePreviewSurfaceProps) {
  if (!file) {
    return <div className="text-sm text-slate-500">Select a file to preview.</div>;
  }

  switch (file.previewKind) {
    case "text":
      return <TextPreview content={file.content} />;
    case "pdf":
      return (
        <div className="h-full overflow-hidden">
          <PdfPreview path={file.path} assetUrl={file.assetUrl} />
        </div>
      );
    case "image":
      return <ImagePreview path={file.path} assetUrl={file.assetUrl} />;
    case "notebook":
      return <NotebookPreview content={file.content} />;
    case "unsupported":
      return <UnsupportedPreview path={file.path} />;
  }
}
