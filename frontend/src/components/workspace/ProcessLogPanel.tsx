import { ScrollArea } from "@/components/ui/scroll-area";
import type { RuntimeLogEntry } from "./model";

interface ProcessLogPanelProps {
  logs: RuntimeLogEntry[];
}

const KIND_STYLES: Record<RuntimeLogEntry["kind"], string> = {
  analyze: "bg-sky-100 text-sky-700",
  operate: "bg-indigo-100 text-indigo-700",
  extract: "bg-emerald-100 text-emerald-700",
  fault: "bg-rose-100 text-rose-700",
  result: "bg-slate-200 text-slate-700",
};

export function ProcessLogPanel({ logs }: ProcessLogPanelProps) {
  return (
    <ScrollArea className="h-full">
      <div className="mt-2 flex flex-col gap-3">
        {logs.length === 0 ? (
          <div className="text-sm text-slate-400">Process log will appear here.</div>
        ) : (
          logs.map((log, index) => (
            <div key={`${index}-${log.timestamp}-${log.title}`} className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
              <div className="flex items-center gap-2">
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${KIND_STYLES[log.kind]}`}>
                  {log.kind}
                </span>
                <span className="text-sm font-medium text-slate-800">{log.title}</span>
              </div>
              {log.detail ? <div className="mt-1 text-sm text-slate-600">{log.detail}</div> : null}
              <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-400">
                {log.agent ? <span>@{log.agent}</span> : null}
                {log.step ? <span>{log.step}</span> : null}
                {typeof log.step_number === "number" && typeof log.total_steps === "number" ? (
                  <span>
                    Step {log.step_number}/{log.total_steps}
                  </span>
                ) : null}
              </div>
            </div>
          ))
        )}
      </div>
    </ScrollArea>
  );
}
