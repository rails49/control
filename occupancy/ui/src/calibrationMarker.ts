import { svg, css } from 'lit';
import type { SVGTemplateResult, CSSResult } from 'lit';
import type { ReferencePoint, WorldPoint } from '@rails49/r49';
import { placeLabel } from './geometry.js';
import type { FrameSize } from './geometry.js';
import { HIGHLIGHT_CLASS } from './highlight.js';

/**
 * Reference-point rendering for SVG. The two exports must be used together
 * (`docs/UI.md` § Markers are modules, not elements).
 */

export const calibrationMarkerStyles: CSSResult = css`
  .calibration-point {
    /* One literal for the whole symbol. Not an --sl-* token: this is ink on an
       arbitrary photograph, not chrome, and it has to stay legible against both
       a dark tunnel mouth and a bright backdrop. */
    --calibration-ink: #22d3ee;
  }

  .calibration-point line,
  .calibration-point circle {
    stroke: var(--calibration-ink);
    stroke-width: 1.5;
    vector-effect: non-scaling-stroke;
  }

  .calibration-point circle {
    fill: none;
  }

  .calibration-point text {
    fill: var(--calibration-ink);
    /* The photograph underneath is arbitrary, so the label carries its own
       contrast rather than relying on what it happens to sit on. */
    stroke: rgba(0, 0, 0, 0.75);
    stroke-width: 3;
    paint-order: stroke;
    /* Monospace is what makes the label's width estimable without measuring
       it — placeLabel counts characters. Changing this face changes what the
       edge flip is deciding against. */
    font-family: var(--sl-font-mono, monospace);
    /* text-anchor and dominant-baseline are deliberately absent: the edge flip
       sets both per element, and a rule here would beat the presentation
       attribute and pin every label to one corner. */
  }
`;

/** At most one decimal. */
function formatMm(value: number): string {
  return String(Math.round(value * 10) / 10);
}

function formatWorld(world: WorldPoint): string {
  return `${formatMm(world.x)}, ${formatMm(world.y)}, ${formatMm(world.z)} mm`;
}

/**
 * A reference point as a crosshair labelled with its world coordinate.
 *
 * @param index Its position in `layout.calibration.points`: points have no id.
 * @param size In image pixels, constant on screen.
 * @param frame The image's bounds. The label flips inwards at an edge.
 * @param highlighted Whether a reveal points at this point (`highlight.ts`).
 */
export function renderCalibrationPoint(
  point: ReferencePoint,
  index: number,
  size: number,
  frame: FrameSize,
  highlighted = false
): SVGTemplateResult {
  const { x, y } = point.px;
  const arm = size / 2;
  const gap = size * 0.18;

  const label = formatWorld(point.world);
  const fontSize = size * 0.42;
  const placement = placeLabel({ x, y }, label, fontSize, gap * 1.6, frame);

  return svg`
    <g
      class="calibration-point ${highlighted ? HIGHLIGHT_CLASS : ''}"
      data-calibration-index="${index}"
    >
      <line x1="${x - arm}" y1="${y}" x2="${x + arm}" y2="${y}" />
      <line x1="${x}" y1="${y - arm}" x2="${x}" y2="${y + arm}" />
      <circle cx="${x}" cy="${y}" r="${gap}" />
      <text
        x="${placement.x}"
        y="${placement.y}"
        text-anchor="${placement.textAnchor}"
        dominant-baseline="${placement.dominantBaseline}"
        font-size="${fontSize}"
      >
        ${label}
      </text>
    </g>
  `;
}
