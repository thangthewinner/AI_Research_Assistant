import { FileText, X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface PendingAttachmentListProps {
  attachments: File[];
  onRemove: (index: number) => void;
}

export function PendingAttachmentList({ attachments, onRemove }: PendingAttachmentListProps) {
  if (attachments.length === 0) {
    return null;
  }

  return (
    <div className="flex flex-wrap gap-2">
      {attachments.map((attachment, index) => (
        <div
          key={`${attachment.name}-${attachment.size}-${index}`}
          className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs text-slate-700"
        >
          <FileText className="h-3.5 w-3.5 shrink-0" />
          <span className="max-w-[180px] truncate">{attachment.name}</span>
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            className="h-5 w-5"
            onClick={() => onRemove(index)}
            aria-label={`Remove ${attachment.name}`}
          >
            <X className="h-3 w-3" />
          </Button>
        </div>
      ))}
    </div>
  );
}
