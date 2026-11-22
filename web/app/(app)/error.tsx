"use client";

import { btn } from "@/components/ui";

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="flex flex-col items-center px-4 py-20 text-center">
      <h1 className="text-xl font-bold text-ink">Something went wrong loading this page</h1>
      <p className="mt-2 max-w-md text-sm text-muted">Your data is safe: nothing was changed. Try again; if it keeps happening, tell the organizers.</p>
      <button type="button" onClick={reset} className={btn.primary + " mt-6"}>Try again</button>
    </div>
  );
}
