interface NotebookPreviewProps {
  content: string;
}

interface NotebookCell {
  cell_type?: string;
  source?: string[] | string;
}

interface NotebookDocument {
  cells?: NotebookCell[];
}

function toCellText(source: NotebookCell["source"]) {
  if (Array.isArray(source)) {
    return source.join("");
  }

  return source ?? "";
}

export function NotebookPreview({ content }: NotebookPreviewProps) {
  let notebook: NotebookDocument | null = null;

  try {
    notebook = JSON.parse(content) as NotebookDocument;
  } catch {
    notebook = null;
  }

  if (!notebook) {
    return <div className="text-sm text-slate-500">Notebook preview is unavailable.</div>;
  }

  return (
    <div className="flex h-full flex-col gap-3 overflow-auto rounded border border-slate-200 bg-white p-4">
      <h3 className="text-sm font-medium text-slate-700">Notebook preview</h3>
      {notebook.cells?.length ? (
        notebook.cells.map((cell, index) => (
          <pre key={index} className="whitespace-pre-wrap break-words rounded bg-slate-50 p-3 text-xs text-slate-700">
            {toCellText(cell.source)}
          </pre>
        ))
      ) : (
        <div className="text-sm text-slate-500">Notebook has no cells.</div>
      )}
    </div>
  );
}
