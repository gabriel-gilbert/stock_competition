// Transaction cost, as shown to students before they trade. The engine charges the real fee at
// execution with the same rule (engine/settings.py fee_for).

export type FeeRule = { bps: number; cap: number | null };

/** Estimated transaction cost of a trade of `value` USD: rounded up to the cent, never above the cap. */
export function estimateFee(value: number, fee: FeeRule): number {
  if (!fee.bps || !(value > 0)) return 0;
  // value x bps / 10000, rounded UP to the cent (toFixed removes floating-point noise like 500.0000001)
  const f = Math.ceil(Number(((value * fee.bps) / 100).toFixed(6))) / 100;
  return fee.cap === null ? f : Math.min(f, fee.cap);
}

