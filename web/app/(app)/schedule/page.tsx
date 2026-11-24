import { getCurrent, getNextCloses, getSettings, getWindows } from "@/lib/data";
import { beijing, day, until, utc } from "@/lib/format";
import { windowState } from "@/lib/windows";
import { Badge, Card, Empty, PageHeader } from "@/components/ui";

export const metadata = { title: "Schedule" };

export default async function Schedule() {
  const comp = (await getCurrent())!;
  const now = new Date();
  const [settings, windows, closes] = await Promise.all([getSettings(comp.id), getWindows(comp.id), getNextCloses()]);
  const continuous = settings?.trading_mode === "CONTINUOUS";
  const deadlinePassed = settings?.initial_deadline ? now >= new Date(settings.initial_deadline) : false;
  const cards = continuous ? "sm:grid-cols-2" : "sm:grid-cols-3";

  return (
    <>
      <PageHeader title="Schedule" sub={`Times in Beijing time, with UTC underneath. Now: ${beijing(now)}.`} />

      {settings && (
        <div className={`mb-4 grid gap-4 ${cards}`}>
          <Card>
            <p className="text-[13px] text-muted">Launch</p><p className="mt-1 text-lg font-bold text-ink">{day(settings.launch_date)}</p>
            <p className="text-[13px] text-muted">{continuous ? "Monday · from then on, every order fills at the next close" : "Monday"}</p>
          </Card>
          {!continuous && <Card>
            <p className="text-[13px] text-muted">Initial portfolio deadline</p>
            <p className="mt-1 text-lg font-bold text-ink">{beijing(settings.initial_deadline).replace(" Beijing", "")}</p>
            <p className="text-[13px] text-muted">{deadlinePassed ? "Passed" : until(settings.initial_deadline!, now)} · {utc(settings.initial_deadline)}</p>
          </Card>}
          <Card><p className="text-[13px] text-muted">Final valuation day</p><p className="mt-1 text-lg font-bold text-ink">{settings.end_date ? day(settings.end_date) : "Not set yet"}</p></Card>
        </div>
      )}

      {continuous && (
        <Card title="When orders fill" className="mb-4">
          <p className="-mt-1 mb-3 text-sm text-muted">
            Trading is open at any time. Each order fills at the next official close of its security&apos;s market, and the
            trade appears about an hour later. Holidays and early closes are taken into account.
          </p>
          <ul className="-mx-5 divide-y divide-line/70">
            {[...closes.values()].map((c) => (
              <li key={c.mic} className="grid gap-1 px-5 py-3 sm:grid-cols-[1fr_180px_240px] sm:items-center">
                <p className="font-semibold text-ink">{c.name}</p>
                <p className="num text-[13px] text-muted">Closes {c.close_time.slice(0, 5)} local ({c.tz.split("/").pop()?.replace("_", " ")})</p>
                <p className="num text-sm text-ink-2 sm:text-right">Next: {beijing(c.next_close, { weekday: true })}</p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {!continuous && <Card title="Monthly trading windows">
        {windows.length === 0 ? (
          <Empty title="No windows scheduled yet">The organizers add each window before it opens. Windows can only be created for the future.</Empty>
        ) : (
          <ol className="-mx-5 divide-y divide-line/70">
            {windows.map((w) => {
              const st = windowState(w, now);
              return (
                <li key={w.id} className="grid gap-2 px-5 py-4 sm:grid-cols-[140px_1fr_auto] sm:items-center">
                  <p className="text-[15px] font-semibold text-ink">Window {w.label}</p>
                  <div className="num text-sm">
                    <p className="text-ink">{beijing(w.opens_at, { weekday: true })} → {beijing(w.closes_at, { weekday: true })}</p>
                    <p className="text-[13px] text-muted">{utc(w.opens_at)} → {utc(w.closes_at)}</p>
                  </div>
                  <div className="sm:text-right">
                    {st === "open" ? <Badge tone="accent">Open now · closes {until(w.closes_at, now)}</Badge>
                      : st === "upcoming" ? <Badge tone="info">Opens {until(w.opens_at, now)}</Badge>
                        : <Badge>Closed</Badge>}
                  </div>
                </li>
              );
            })}
          </ol>
        )}
        <p className="mt-4 text-[13px] text-muted">
          Orders placed during a window fill at the first official close of each security&apos;s exchange after submission.
        </p>
      </Card>}
    </>
  );
}
