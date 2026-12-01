/**
 * A locomotive's speed curve as the page reads it, and a train's top speed
 * from its addresses' curves (#1480).
 *
 * `curves` publishes a row on `tc49/curves/state/curve/<addr>` for every
 * addressed locomotive car of the loaded railroad (#1469, #1478). The page
 * reads its `addr` and its `top`, the locomotive's top speed in mm/s on the
 * track, and no other field. A train runs at most at the lowest top of its
 * locomotives, which is where `layout` holds it (#1470), so the throttle's
 * lever runs to that in scale km/h.
 *
 * No DOM: the panel holds the tops and the throttle reads them through here.
 */

import type { Scale } from "./settings.js";
import type { TraceEvent } from "./trace.js";

/** A train's top speed in scale km/h where none of its addresses has a
 *  curve row, or the scale has not been said. */
export const ASSUMED_TOP_KMH = 250;

/** Each scale and the `n` of its ratio 1:n: the page's copy of
 *  `SCALE_RATIOS` in `tc49.lib.settings`, which a Python test holds it to. */
export const SCALE_DENOMINATORS: Record<Scale, number> = {
  Z: 220,
  N: 160,
  TT: 120,
  H0: 87,
  S: 64,
  "0": 45,
  "1": 32,
  G: 22.5,
};

/** A speed in mm/s on the track at `scale` as scale km/h: in N, 434.03 mm/s
 *  is 250 km/h. */
export function kmhOf(mmPerS: number, scale: Scale): number {
  return (mmPerS * 3600 * SCALE_DENOMINATORS[scale]) / 1_000_000;
}

/** A `curve` event's address and top speed in mm/s: `addr` a non-empty
 *  string and `top` a finite number above 0. `null` for any other event, or
 *  a row that does not read so. */
export function curveTop(event: TraceEvent): { addr: string; top: number } | null {
  if (event.event !== "curve") return null;
  const { addr, top } = event;
  if (typeof addr !== "string" || addr === "") return null;
  if (typeof top !== "number" || !Number.isFinite(top) || top <= 0) return null;
  return { addr, top };
}

/**
 * A train's top speed in whole scale km/h: the lowest `top` in `tops`
 * (address → mm/s) of the train's `addresses`, at `scale`, rounded down. A
 * hair under a whole km/h, as a mm/s printed in full makes it, counts as that
 * km/h. `ASSUMED_TOP_KMH` where none of the addresses has a row or `scale` is
 * `null`.
 */
export function topKmh(
  addresses: readonly string[],
  tops: ReadonlyMap<string, number>,
  scale: Scale | null,
): number {
  if (scale === null) return ASSUMED_TOP_KMH;
  const known = addresses.flatMap((addr) => {
    const top = tops.get(addr);
    return top === undefined ? [] : [top];
  });
  if (known.length === 0) return ASSUMED_TOP_KMH;
  return Math.floor(kmhOf(Math.min(...known), scale) + 1e-6);
}
