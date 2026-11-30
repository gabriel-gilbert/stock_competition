import type { Quote } from "@/lib/data";

/** Too little traded each day to BUY: the same rule as the database's LOW_VOLUME check (shown before a
 *  student tries). No figure = allowed; 0 = rule off; selling is never checked. */
export function lowVolume(q: Pick<Quote, "avg_daily_value_usd"> | null | undefined, minDailyValue: number | string | null | undefined) {
  const min = Number(minDailyValue ?? 0);
  return min > 0 && q?.avg_daily_value_usd != null && Number(q.avg_daily_value_usd) < min;
}
