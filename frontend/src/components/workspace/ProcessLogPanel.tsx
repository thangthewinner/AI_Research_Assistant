import { ScrollArea } from "@/components/ui/scroll-area";

interface ProcessLogPanelProps {
  logs: string[];
}

export function ProcessLogPanel({ logs }: ProcessLogPanelProps) {
  return (
    <ScrollArea className="h-full">
      <div className="mt-2 flex flex-col gap-1">
        {logs.length === 0 ? (
          <div className="text-sm text-slate-400">Process log will appear here.</div>
        ) : (
          logs.map((log, index) => (
            <div key={`${index}-${log}`} className="font-mono text-sm text-slate-600">
              {log}
            </div>
          ))
        )}
      </div>
    </ScrollArea>
  );
}
