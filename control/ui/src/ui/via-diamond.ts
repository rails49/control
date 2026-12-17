/**
 * The open diamond that marks a via end in a train's colour: on a request's
 * via ends before its route is chosen (#2108). The colour is set by
 * `trainStyle`, and `tc-canvas.styles.ts`'s `.via` rule paints it.
 */

import { svg, type SVGTemplateResult } from "lit";

import type { TrainColour } from "../colour.generated.js";
import { DIAMOND, trainStyle } from "../render/units.js";

/** The diamond centred on (`x`, `y`). */
export function diamond(x: number, y: number, colour: TrainColour | undefined): SVGTemplateResult {
  const r = DIAMOND;
  const points = `${x},${y - r} ${x + r},${y} ${x},${y + r} ${x - r},${y}`;
  return svg`<polygon class="via" points=${points} style=${trainStyle(colour)} />`;
}
