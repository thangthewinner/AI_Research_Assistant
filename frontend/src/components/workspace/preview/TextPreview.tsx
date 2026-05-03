interface TextPreviewProps {
  content: string;
}

export function TextPreview({ content }: TextPreviewProps) {
  return <pre className="text-xs whitespace-pre-wrap break-all">{content || "(empty file)"}</pre>;
}
