"use client";

import { Button } from "@/components/ui/button";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}): React.ReactElement {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-lg font-semibold">Application Error</h1>
      <p className="text-sm text-muted-foreground">
        {error.message || "An unexpected frontend error occurred."}
      </p>
      <Button onClick={reset}>Try Again</Button>
    </main>
  );
}
