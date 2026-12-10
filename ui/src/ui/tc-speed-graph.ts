/**
 * A locomotive's speed against time on the throttle's test
 * (`model/momentum.ts`), drawn from its four motion numbers (#1636): the
 * speed, the speed asked, and the speed of the same locomotive with no
 * full-power limit. Under it, the time to reach the maximum speed, the same
 * with no limit, and the time to stop.
 *
 * It reads no bus and no store. It moves to `rails49/look` when a second UI
 * wants a graph.
 */

import { LitElement, html, svg } from "lit";
import { customElement, property } from "lit/decorators.js";

import { speeds, STEP_S, trial } from "../model/momentum.js";
import { MOTION_DEFAULTS, type Motion } from "../model/stock.js";
import { speedGraphStyles } from "./tc-speed-graph.styles.js";

/** The drawing's size in its own units, and the margins the axes' numbers
 *  stand in. */
const WIDTH = 600;
const HEIGHT = 280;
const LEFT = 44;
const BOTTOM = 26;
const TOP = 10;
const RIGHT = 10;

/** How far the speed axis goes above the maximum speed, as a factor of it. */
const HEADROOM = 1.1;

/** Roughly how many gridlines each axis has. */
const LINES = 6;

@customElement("tc-speed-graph")
export class TcSpeedGraph extends LitElement {
  static override styles = speedGraphStyles;

  /** The four numbers the graph is drawn from. */
  @property({ attribute: false }) motion: Record<Motion, number> = MOTION_DEFAULTS;

  override render() {
    const run = trial(this.motion);
    const free = { ...this.motion, full_power: Infinity };
    const asks = run.samples.map((one) => one.asked);
    const freeSpeeds = speeds(free, asks);
    const end = run.samples.at(-1)!.at;
    const top = this.motion.max_speed;
    const x = (at: number) => LEFT + (at / end) * (WIDTH - LEFT - RIGHT);
    const y = (speed: number) =>
      HEIGHT - BOTTOM - (speed / (top * HEADROOM)) * (HEIGHT - BOTTOM - TOP);
    const line = (points: [number, number][], kind: string) =>
      svg`<polyline class=${kind} points=${points
        .map(([at, speed]) => `${x(at).toFixed(1)},${y(speed).toFixed(1)}`)
        .join(" ")}></polyline>`;
    // A speed asked holds until the next is asked, so its line is a stair.
    const stair = asks.flatMap((asked, at): [number, number][] => [
      [at * STEP_S, asked],
      [Math.min(at + 1, asks.length - 1) * STEP_S, asked],
    ]);
    const curve = (values: number[]) =>
      values.map((speed, at): [number, number] => [at * STEP_S, speed]);
    return html`
      <svg viewBox="0 0 ${WIDTH} ${HEIGHT}" role="img" aria-label="Speed against time">
        ${ticks(top).map(
          (speed) => svg`
            <line class="grid" x1=${LEFT} x2=${WIDTH - RIGHT} y1=${y(speed)} y2=${y(speed)}></line>
            <text class="speed" x=${LEFT - 6} y=${y(speed) + 4}>${speed}</text>
          `,
        )}
        ${ticks(end).map(
          (at) => svg`
            <line class="grid" x1=${x(at)} x2=${x(at)} y1=${TOP} y2=${HEIGHT - BOTTOM}></line>
            <text class="time" x=${x(at)} y=${HEIGHT - 8}>${at} s</text>
          `,
        )}
        <text class="unit" x=${LEFT + 4} y=${TOP + 12}>km/h</text>
        ${line(stair, "asked")} ${line(curve(freeSpeeds), "free")}
        ${line(
          curve(run.samples.map((one) => one.speed)),
          "speed",
        )}
      </svg>
      <dl>
        <div class="key speed">
          <dt>Speed reaches ${top} km/h in</dt>
          <dd class="up">${seconds(run.up)}</dd>
        </div>
        <div class="key free">
          <dt>With no full-power limit</dt>
          <dd class="free-up">${seconds(trial(free).up)}</dd>
        </div>
        <div>
          <dt>Stops in</dt>
          <dd class="stop">${seconds(run.stop)}</dd>
        </div>
        <div class="key asked">
          <dt>Speed asked</dt>
        </div>
      </dl>
    `;
  }
}

/** A time as the graph says it. */
function seconds(at: number): string {
  return `${at.toFixed(1)} s`;
}

/** Round numbers from 0 to `most`, about `LINES` of them: steps of 1, 2 or
 *  5 times a power of ten. */
function ticks(most: number): number[] {
  const rough = most / LINES;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((one) => one * power).find((one) => one >= rough)!;
  const out: number[] = [];
  for (let at = 0; at <= most + 1e-9; at += step) out.push(Number(at.toPrecision(6)));
  return out;
}

declare global {
  interface HTMLElementTagNameMap {
    "tc-speed-graph": TcSpeedGraph;
  }
}
