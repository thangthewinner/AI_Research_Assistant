import { ReaderPane } from "./ReaderPane";
import type { PreviewableFile, ReaderTab } from "./model";

interface WorkspacePanelProps {
  tabs: ReaderTab[];
  activeTabId: string | null;
  previewFile: PreviewableFile | null;
  logs: string[];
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
