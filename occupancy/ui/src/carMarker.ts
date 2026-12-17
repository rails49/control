import { svg, css } from 'lit';
import type { SVGTemplateResult, CSSResult } from 'lit';
import type { CarLabel, Point } from '@rails49/r49';
import { boxCorners } from './detection.js';
import type { Detection } from './detection.js';
import { carCorners, placeLabel } from './geometry.js';
import { HIGHLIGHT_CLASS } from './highlight.js';
import type { CoupledEnds, FrameSize } from './geometry.js';

/**
 * Rendering for SVG of a car, a coupling, the car a chain would write next, and
 * a detection. The exports must be used together (`docs/UI.md` § Markers are
 * modules, not elements).
 */

/**
 * Sets the ink and the fill together: one alone is a fill of one colour inside
 * an outline of another.
 */
function detectionInk(ink: string | null): string {
  if (!ink) return '';
  return `--car-ink:${ink};--detection-fill:color-mix(in srgb, ${ink} 22%, transparent)`;
}

export const carMarkerStyles: CSSResult = css`
  .car,
  .coupler,
  .car-pending,
  .detection {
    /* One literal for the whole symbol, for the same reason the crosshair and
       the diamond each have one: this is ink on an arbitrary photograph rather
       than chrome, and it has to stay legible over both a dark tunnel mouth and
       a bright backdrop. The coupler and the band in flight are the same ink
       because they are the same object at a different moment.

       It is a **default**, not a constant: the editor's findings queue
       overrides it per object with the finding's colour (#87). One custom
       property, set on the group, is what lets a whole symbol recolour
       together — the same one-override mechanism .car.unknown-class and the
       sensor's data-state use. */
    --car-ink: #f472b6;
  }

  .car polygon {
    stroke: var(--car-ink);
    stroke-width: 1.5;
    vector-effect: non-scaling-stroke;
    /* Mixed from --car-ink rather than written as a second literal, so an
       override recolours the wash with the outline instead of leaving a pink
       fill inside a red border. Identical to the old
       rgba(244, 114, 182, 0.16) at the default ink.

       Translucent, and that is the requirement rather than a taste: the
       rectangle is read *against the car underneath it*, which is how a labeler
       tells a label that covers the car from one that does not. */
    fill: color-mix(in srgb, var(--car-ink) 16%, transparent);
  }

  .car line {
    stroke: var(--car-ink);
    stroke-width: 1.5;
    vector-effect: non-scaling-stroke;
  }

  .car circle {
    fill: var(--car-ink);
    stroke: rgba(0, 0, 0, 0.75);
    stroke-width: 1;
    vector-effect: non-scaling-stroke;
  }

  /* A coupling reads as a joint rather than as an end: the same ink, a wider
     ring, and a light outline so it stays visible where two cars overlap. */
  .coupler circle {
    fill: var(--car-ink);
    stroke: rgba(255, 255, 255, 0.9);
    stroke-width: 2;
    vector-effect: non-scaling-stroke;
  }

  /* The band in flight is dashed, so a chain in progress is never mistaken for
     a car that has been written. Nothing about it is in the manifest. */
  .car-pending polygon,
  .car-pending line {
    stroke: var(--car-ink);
    stroke-width: 1.5;
    stroke-dasharray: 8 6;
    vector-effect: non-scaling-stroke;
    fill: none;
  }

  .car-pending circle {
    fill: var(--car-ink);
    stroke: rgba(0, 0, 0, 0.75);
    stroke-width: 1;
    vector-effect: non-scaling-stroke;
  }

  /* A class the authored vocabulary does not name. Red rather than the car's
     magenta, and the whole symbol changes colour rather than gaining a badge:
     the label is *wrong*, not annotated, and the thing that has to be findable
     on a photograph of a whole layout is the car. One override of the ink
     literal recolours the chord, the rectangle and the handles together. */
  .car.unknown-class,
  .car-pending.refused {
    --car-ink: #ef4444;
  }

  /* What the model said, against what a human authored. Same ink, because it is
     the same kind of object — a car — and a fifth colour would claim otherwise.
     What differs is the assertion: an authored label is a filled rectangle,
     because its whole job is to be read against the car underneath it; a
     detection is an unfilled outline, because nothing is being checked by eye
     and a wash over every car in the frame would bury the photograph the live
     view exists to watch. The outline is solid. */
  .detection polygon {
    stroke: var(--car-ink);
    stroke-width: 2;
    vector-effect: non-scaling-stroke;
    /* Unfilled by default, which is the live view: nothing is checked by eye
       there. The editor's findings queue passes an ink and gets a wash with it,
       so a box can be read *over* a label's rectangle without either one hiding
       the photograph — the two are drawn together only there (#87). A fallback
       rather than an override so the live view's appearance is untouched. */
    fill: var(--detection-fill, none);
  }

  .car text {
    fill: var(--car-ink);
    /* The photograph underneath is arbitrary, so the label carries its own
       contrast rather than relying on what it happens to sit on — the same
       reason the sensor's name does. */
    stroke: rgba(0, 0, 0, 0.75);
    stroke-width: 3;
    paint-order: stroke;
    /* Monospace is what makes the label's width estimable without measuring
       it — placeLabel counts characters. */
    font-family: var(--sl-font-mono, monospace);
    /* text-anchor and dominant-baseline are set per element by the edge flip. */
  }
`;

/**
 * The rectangle is a world size, derived from the DPT. The handles and the
 * label are screen sizes.
 */
export interface CarSymbolSize {
  /** `null` when calibration resolves none: then no rectangle is drawn. */
  readonly dpt: number | null;
  /** Endpoint handle diameter in image pixels, constant on screen. */
  readonly handlePx: number;
  /** Warning label font size in image pixels, constant on screen. */
  readonly labelPx: number;
}

const NO_COUPLED_ENDS: CoupledEnds = { p0: false, p1: false };

/**
 * A car whose class names no entry of the vocabulary. The caller decides that;
 * the car is drawn red with the class beside it.
 */
export interface CarWarning {
  /** The offending class, drawn beside the car. */
  readonly text: string;
  /** The image bounds, so the label flips inwards at an edge. */
  readonly frame: FrameSize;
}


/**
 * A car as its chord, its width rectangle, and a handle at each free end.
 *
 * @param coupled Which ends a shared handle covers ({@link renderCoupler}).
 *   They get no handle here.
 * @param highlighted Whether a reveal points at this car (`highlight.ts`).
 */
export function renderCar(
  car: CarLabel,
  size: CarSymbolSize,
  coupled: CoupledEnds = NO_COUPLED_ENDS,
  warning: CarWarning | null = null,
  highlighted = false,
  /**
   * The ink in place of the default, or `null`. Ignored with `warning`, which
   * must stay legible.
   */
  ink: string | null = null
): SVGTemplateResult {
  const { p0, p1 } = car;
  const corners = size.dpt === null ? null : carCorners(p0, p1, size.dpt);
  const handle = size.handlePx / 2;

  return svg`
    <g
      class="car ${warning ? 'unknown-class' : ''} ${highlighted ? HIGHLIGHT_CLASS : ''}"
      data-label-id="${car.id}"
      style="${warning || !ink ? '' : `--car-ink:${ink}`}"
    >
      ${
        corners
          ? svg`<polygon points="${corners.map(c => `${c.x},${c.y}`).join(' ')}" />`
          : ''
      }
      <line x1="${p0.x}" y1="${p0.y}" x2="${p1.x}" y2="${p1.y}" />
      ${coupled.p0 ? '' : svg`<circle cx="${p0.x}" cy="${p0.y}" r="${handle}" />`}
      ${coupled.p1 ? '' : svg`<circle cx="${p1.x}" cy="${p1.y}" r="${handle}" />`}
      ${warning ? renderWarningLabel(car, size, warning) : ''}
    </g>
  `;
}

/**
 * At the midpoint: an end may be a coupling shared with a neighbour, whose own
 * label would sit on top of this one.
 */
function renderWarningLabel(
  car: CarLabel,
  size: CarSymbolSize,
  warning: CarWarning
): SVGTemplateResult {
  const mid = { x: (car.p0.x + car.p1.x) / 2, y: (car.p0.y + car.p1.y) / 2 };
  const text = `⚠ ${warning.text}`;
  const placement = placeLabel(mid, text, size.labelPx, size.labelPx * 0.7, warning.frame);

  return svg`
    <text
      x="${placement.x}"
      y="${placement.y}"
      text-anchor="${placement.textAnchor}"
      dominant-baseline="${placement.dominantBaseline}"
      font-size="${size.labelPx}"
    >
      ${text}
    </text>
  `;
}

/** Of a free end's handle. */
const COUPLER_HANDLE_RATIO = 1.5;

/**
 * The one handle of a coupling, at a pixel from `couplerPoints`. Drawn once
 * however many car ends meet there.
 */
export function renderCoupler(at: Point, size: CarSymbolSize): SVGTemplateResult {
  return svg`
    <g class="coupler">
      <circle cx="${at.x}" cy="${at.y}" r="${(size.handlePx / 2) * COUPLER_HANDLE_RATIO}" />
    </g>
  `;
}

/** The next car of a live chain. View state, never in the manifest. */
export interface PendingCar {
  /** The dot the next car starts from. */
  readonly anchor: Point;
  /** Where the next click would land, in image pixels. Equals `anchor` before the pointer moves. */
  readonly to: Point;
  /** Whether a click there would be refused: drawn red, to the pointer. */
  readonly refused?: boolean;
}

/**
 * The car the next click would write, dashed. Until the pointer moves its
 * rectangle has no length, and only the handle shows.
 */
export function renderPendingCar(pending: PendingCar, size: CarSymbolSize): SVGTemplateResult {
  const { anchor, to, refused } = pending;
  const corners = size.dpt === null ? null : carCorners(anchor, to, size.dpt);

  return svg`
    <g class="car-pending${refused ? ' refused' : ''}">
      ${
        corners
          ? svg`<polygon points="${corners.map(c => `${c.x},${c.y}`).join(' ')}" />`
          : ''
      }
      <line x1="${anchor.x}" y1="${anchor.y}" x2="${to.x}" y2="${to.y}" />
      <circle cx="${anchor.x}" cy="${anchor.y}" r="${size.handlePx / 2}" />
    </g>
  `;
}

/**
 * One L0 detection as an outline, at the width the model gave and not the
 * DPT-derived one, so the model's error shows.
 */
export function renderDetection(
  detection: Detection,
  /** The outline's ink, with a translucent fill of it. `null` is the default ink and no fill. */
  ink: string | null = null
): SVGTemplateResult {
  const corners = boxCorners(detection);

  return svg`
    <g class="detection" style="${detectionInk(ink)}">
      <polygon points="${corners.map(c => `${c.x},${c.y}`).join(' ')}" />
    </g>
  `;
}
