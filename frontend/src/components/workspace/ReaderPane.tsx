import { FilePreviewSurface } from "./FilePreviewSurface";
import { OpenFileTabs } from "./OpenFileTabs";
import type { PreviewableFile, ReaderTab } from "./model";
import { ProcessLogPanel } from "./ProcessLogPanel";

interface ReaderPaneProps {
  tabs: ReaderTab[];
  activeTabId: string | null;
  previewFile: PreviewableFile | null;
  logs: string[];
  onActivateTab: (tabId: string) => void;
  onCloseTab: (tabId: string) => void;
}

export function ReaderPane({
  tabs,
  activeTabId,
  previewFile,
  logs,
  onActivateTab,
  onCloseTab,
}: ReaderPaneProps) {
  const activeTab = tabs.find((tab) => tab.id === activeTabId) ?? tabs[0] ?? null;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
      <OpenFileTabs
        tabs={tabs}
        activeTabId={activeTab?.id ?? null}
        onActivate={onActivateTab}
        onClose={onCloseTab}
      />
      <div className="min-h-0 flex-1 overflow-auto">
        {activeTab?.kind === "log" ? (
          <ProcessLogPanel logs={logs} />
        ) : (
          <FilePreviewSurface file={previewFile} />
        )}
      </div>
    </div>
  );
}
