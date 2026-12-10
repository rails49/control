/**
 * The page's copy of `layout`'s speed rule (docs/layout/README.md, "How
 * soon"), run on the throttle's test the speed graph draws (#1636).
 *
 * Each expected time is worked by hand from the rule as a smooth curve:
 * `A` up to the full-power speed `K`, `A` × `K` ÷ `v` above it, so from `K`
 * to `v` takes (`v`² − `K`²) ÷ (2 `A` `K`). The rule goes in 0.1 s steps, so
 * each time is held to within a step.
 */

import { describe, expect, it } from "vitest";

import { speeds, STEP_S, trial, type Sample } from "../src/model/momentum.js";
import type { Motion } from "../src/model/stock.js";

const LOCO: Record<Motion, number> = {
  acceleration: 30,
  deceleration: 45,
  max_speed: 60,
  full_power: 33,
};

/** When the speed first reaches `speed`. */
function when(samples: Sample[], speed: number): number {
  return samples.find((one) => one.speed >= speed - 1e-9)!.at;
}

/** How far apart two times are. */
function off(at: number, worked: number): number {
  return Math.abs(at - worked);
}

describe("the throttle's test", () => {
  it("gains at Up to 20 km/h, which takes 20/30 s", () => {
    expect(off(when(trial(LOCO).samples, 20), 20 / 30)).toBeLessThanOrEqual(STEP_S);
  });

  it("reaches 60 km/h in about 3.4 s, as docs/layout/README.md says", () => {
    // K = 19.8: 19.8 / 30 + (60² − 19.8²) / (2 × 30 × 19.8) = 0.66 + 2.70 s.
    expect(off(trial(LOCO).up, 3.36)).toBeLessThanOrEqual(STEP_S);
  });

  it("reaches the maximum in maximum ÷ Up with full power above 100 %", () => {
    expect(off(trial({ ...LOCO, full_power: 101 }).up, 60 / 30)).toBeLessThanOrEqual(STEP_S);
    expect(off(trial({ ...LOCO, full_power: Infinity }).up, 2)).toBeLessThanOrEqual(STEP_S);
  });

  it("stops in maximum ÷ Down", () => {
    expect(off(trial(LOCO).stop, 60 / 45)).toBeLessThanOrEqual(STEP_S);
    expect(off(trial({ ...LOCO, deceleration: 10 }).stop, 6)).toBeLessThanOrEqual(STEP_S);
  });

  it("asks the maximum from 0 s and 0 two seconds after the speed reaches it", () => {
    const { samples, up } = trial(LOCO);
    const asked = samples.filter((one) => one.asked === 60);
    expect(asked[0]!.at).toBe(0);
    expect(off(asked.at(-1)!.at + STEP_S, up + 2)).toBeLessThan(1e-9);
  });
});

describe("the speeds under the same asks", () => {
  it("of a locomotive with no full-power limit reach the maximum sooner", () => {
    const { samples } = trial(LOCO);
    const free = speeds(
      { ...LOCO, full_power: Infinity },
      samples.map((one) => one.asked),
    );
    expect(free.indexOf(60) * STEP_S).toBeCloseTo(2, 5);
    expect(free.at(-1)).toBe(0);
  });
});
