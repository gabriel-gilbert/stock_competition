export default function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading" className="animate-pulse">
      <div className="mb-5 h-8 w-48 rounded-lg bg-line/70" />
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="h-80 rounded-[var(--radius-card)] bg-surface shadow-card lg:col-span-2" />
        <div className="h-80 rounded-[var(--radius-card)] bg-surface shadow-card" />
      </div>
    </div>
  );
}
