"use client";

import { useActionState, type ReactNode } from "react";
import { useFormStatus } from "react-dom";
import { Loader2 } from "lucide-react";
import type { ActionState } from "@/lib/actions";
import { btn, cx } from "@/components/ui";

export function Submit({ children, variant = "primary", className, pendingText }: {
  children: ReactNode; variant?: keyof typeof btn; className?: string; pendingText?: string;
}) {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending} aria-busy={pending} className={cx(btn[variant], className)}>
      {pending && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {pending ? pendingText ?? children : children}
    </button>
  );
}

export function Result({ state }: { state: ActionState }) {
  if (!state) return null;
  return (
    <p key={state.at} role={state.ok ? "status" : "alert"} data-testid="form-result"
      className={cx("rounded-lg px-3 py-2.5 text-sm", state.ok ? "bg-info-soft text-accent-ink" : "bg-warn-soft text-warn")}>
      {state.message}
    </p>
  );
}

/** A form wired to a server action, showing its result message underneath. */
export function ActionForm({ action, children, className, resultFirst = false }: {
  action: (s: ActionState, fd: FormData) => Promise<ActionState>;
  children: ReactNode;
  className?: string;
  resultFirst?: boolean;
}) {
  const [state, run] = useActionState(action, null);
  return (
    <form action={run} className={className}>
      {resultFirst && <Result state={state} />}
      {children}
      {!resultFirst && <Result state={state} />}
    </form>
  );
}
