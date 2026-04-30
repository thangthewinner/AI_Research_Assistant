import Image from "next/image";

interface ImagePreviewProps {
  path: string;
  assetUrl: string;
}

export function ImagePreview({ path, assetUrl }: ImagePreviewProps) {
  return (
    <div className="flex h-full items-center justify-center overflow-auto rounded border border-slate-200 bg-slate-50 p-4">
      <div className="relative h-full w-full">
        <Image
          src={assetUrl}
          alt={path.split("/").pop() ?? path}
          fill
          unoptimized
          className="object-contain"
        />
      </div>
    </div>
  );
}
