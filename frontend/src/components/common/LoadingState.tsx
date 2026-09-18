import { Loader2 } from "lucide-react";

import { cn } from "@/lib/utils";

interface LoadingStateProps {
  label?: string;
  className?: string;
}

/** Inline loading indicator for a section of a page. */
export function LoadingState({ label = "Loading...", className }: LoadingStateProps) {
  return (
    <div
      className={cn(
        "text-muted-foreground flex flex-col items-center justify-center gap-2 py-16 text-sm",
        className,
      )}
    >
      <Loader2 className="size-5 animate-spin" />
      <span>{label}</span>
    </div>
  );
}

/** Full-viewport loading screen, used while restoring a session on app load. */
export function FullPageLoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="bg-background flex min-h-svh flex-col items-center justify-center gap-3">
      <Loader2 className="text-primary size-6 animate-spin" />
      <span className="text-muted-foreground text-sm">{label}</span>
    </div>
  );
}
