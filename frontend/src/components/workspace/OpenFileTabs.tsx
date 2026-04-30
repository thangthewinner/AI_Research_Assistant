import { Button } from "@/components/ui/button";
import type { ReaderTab } from "./model";

interface OpenFileTabsProps {
  tabs: ReaderTab[];
  activeTabId: string | null;
  onActivate: (tabId: string) => void;
  onClose: (tabId: string) => void;
}

export function OpenFileTabs({ tabs, activeTabId, onActivate, onClose }: OpenFileTabsProps) {
  return (
    <div className="overflow-x-auto border-b border-slate-200 pb-2 whitespace-nowrap">
      <div className="inline-flex min-w-full gap-2">
        {tabs.map((tab) => {
          const active = tab.id === activeTabId;
          return (
            <div key={tab.id} className="inline-flex shrink-0 items-center gap-1">
              <button
                type="button"
                onClick={() => onActivate(tab.id)}
                className={`rounded px-2 py-1 text-sm ${
                  active ? "bg-indigo-50 text-indigo-700" : "bg-slate-100 text-slate-700"
                }`}
              >
                {tab.name}
              </button>
              {tab.kind === "file" && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  className="h-6 w-6"
                  onClick={() => onClose(tab.id)}
                  aria-label={`Close ${tab.name}`}
                >
                  ×
                </Button>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
