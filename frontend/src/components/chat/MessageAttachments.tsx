import { FileText } from "lucide-react";
import type { ChatAttachment } from "@/lib/api";

interface MessageAttachmentsProps {
  attachments: ChatAttachment[];
  onOpen?: (attachment: ChatAttachment) => void;
}

export function MessageAttachments({ attachments, onOpen }: MessageAttachmentsProps) {
  if (attachments.length === 0) {
    return null;
  }

  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {attachments.map((attachment, index) => {
        const content = (
          <>
            <FileText className="h-3.5 w-3.5 shrink-0" />
            <span className="max-w-[200px] truncate">{attachment.name}</span>
          </>
        );

        if (onOpen) {
          return (
            <button
              key={`${attachment.path ?? attachment.name}-${index}`}
              type="button"
              onClick={() => onOpen(attachment)}
              className="flex items-center gap-2 rounded-md border border-white/20 bg-white/10 px-2 py-1 text-xs text-inherit transition-colors hover:bg-white/20"
            >
              {content}
            </button>
          );
        }

        return (
          <div
            key={`${attachment.path ?? attachment.name}-${index}`}
            className="flex items-center gap-2 rounded-md border border-white/20 bg-white/10 px-2 py-1 text-xs text-inherit"
          >
            {content}
          </div>
        );
      })}
    </div>
  );
}
