import { ReaderPane } from "./ReaderPane";
import type { PreviewableFile, ReaderTab, RuntimeLogEntry } from "./model";

interface WorkspacePanelProps {
  tabs: ReaderTab[];
  activeTabId: string | null;
  previewFile: PreviewableFile | null;
  logs: RuntimeLogEntry[];
  onActivateTab: (tabId: string) => void;
  onCloseTab: (tabId: string) => void;
}

export function WorkspacePanel({
  tabs,
  activeTabId,
  previewFile,
  logs,
  onActivateTab,
  onCloseTab,
}: WorkspacePanelProps) {
  return (
    <ReaderPane
      tabs={tabs}
      activeTabId={activeTabId}
      previewFile={previewFile}
      logs={logs}
      onActivateTab={onActivateTab}
      onCloseTab={onCloseTab}
    />
  );
}
