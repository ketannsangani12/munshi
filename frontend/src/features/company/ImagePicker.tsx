import { useEffect, useRef, useState } from "react";
import { ImagePlus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const MAX_BYTES = 2 * 1024 * 1024;
const ACCEPT = "image/png,image/jpeg,image/webp";

interface ImagePickerProps {
  label: string;
  /** The saved image, if any. */
  currentUrl: string | null;
  /** undefined = unchanged, File = replace, null = remove. */
  value: File | null | undefined;
  onChange: (value: File | null | undefined) => void;
  /** Tailwind sizing for the drop area, e.g. "size-44" or "h-36 w-full". */
  className?: string;
  hint: string;
}

/** Click-to-upload image tile with preview, used for the firm logo and signature. */
export function ImagePicker({
  label,
  currentUrl,
  value,
  onChange,
  className,
  hint,
}: ImagePickerProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(
    () => () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    },
    [previewUrl],
  );

  const shown = value instanceof File ? previewUrl : value === null ? null : currentUrl;

  const pick = (file: File | undefined) => {
    if (!file) return;
    if (!ACCEPT.split(",").includes(file.type)) {
      setError("Upload a PNG, JPG or WEBP image.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("Image must be 2 MB or smaller.");
      return;
    }
    setError(null);
    setPreviewUrl((previous) => {
      if (previous) URL.revokeObjectURL(previous);
      return URL.createObjectURL(file);
    });
    onChange(file);
  };

  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        aria-label={shown ? `Change ${label.toLowerCase()}` : `Upload ${label.toLowerCase()}`}
        className={cn(
          "group bg-muted/40 hover:border-primary focus-visible:ring-ring relative flex items-center justify-center overflow-hidden rounded-xl border transition-colors focus-visible:ring-2 focus-visible:outline-none",
          !shown && "border-dashed",
          className,
        )}
      >
        {shown ? (
          <>
            <img src={shown} alt={label} className="size-full object-contain" />
            <span className="absolute inset-x-0 bottom-0 bg-black/55 py-1 text-xs text-white opacity-0 transition-opacity group-hover:opacity-100">
              Change {label.toLowerCase()}
            </span>
          </>
        ) : (
          <span className="text-muted-foreground flex flex-col items-center gap-1.5 px-3 text-center text-sm">
            <ImagePlus className="size-6" aria-hidden />
            Add {label.toLowerCase()}
            <span className="text-xs">{hint}</span>
          </span>
        )}
      </button>
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(event) => {
          pick(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      {shown && (
        <Button type="button" variant="ghost" size="sm" onClick={() => onChange(null)}>
          <Trash2 className="size-4" />
          Remove {label.toLowerCase()}
        </Button>
      )}
      {error && <p className="text-destructive text-sm">{error}</p>}
    </div>
  );
}
