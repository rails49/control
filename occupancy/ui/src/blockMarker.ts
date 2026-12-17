import { svg, css, nothing } from 'lit';
import type { SVGTemplateResult, CSSResult } from 'lit';
import type { Point } from '@rails49/r49';
import { estimateLabelWidthPx } from './geometry.js';
import type { Rect } from './geometry.js';
import { HIGHLIGHT_CLASS } from './highlight.js';
import { placeLineLabel } from './lineLabel.js';

/**
 * Block rendering for SVG. The exports must be used together (`docs/UI.md` §
 * Markers are modules, not elements), with `renderBlockBand` for every block
 * before `renderBlockLabel` for any, so no band covers a label.
 */

export const blockMarkerStyles: CSSResult = css`
  .block,
  .block-label,
  .block-pending {
    --block-ink: #fb923c;
    pointer-events: none;
  }

  .block.marked,
  .block-label.marked {
    --block-ink: #ef4444;
  }

  .block polyline {
    fill: none;
    stroke: var(--block-ink);
    stroke-opacity: 0.6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .block-pending circle {
    fill: var(--block-ink);
    stroke: rgba(0, 0, 0, 0.75);
  }

  .block-label rect {
    fill: rgba(0, 0, 0, 0.8);
  }

  .block-label text {
    fill: var(--block-ink);
    font-family: var(--sl-font-mono, monospace);
  }
`;

/** What Setup draws of a block. `marked` is a block with no length. */
export interface BlockDrawing {
  readonly name: string;
  readonly points: readonly Point[];
  readonly label: string;
  readonly marked: boolean;
}

/** The screen-constant sizes a block is drawn at, in image pixels. */
export interface BlockSymbolSize {
  readonly strokePx: number;
  /** Diameter of the first end's dot. */
  readonly dotPx: number;
  readonly labelPx: number;
}

/** A block's band, dashed where marked. `highlighted` is whether a reveal points at the block. */
export function renderBlockBand(block: BlockDrawing, size: BlockSymbolSize, highlighted = false): SVGTemplateResult {
  const width = size.strokePx * 3;
  return svg`
    <g class="block ${block.marked ? 'marked' : ''} ${highlighted ? HIGHLIGHT_CLASS : ''}">
      <polyline
        points=${block.points.map(p => `${p.x},${p.y}`).join(' ')}
        stroke-width=${width}
        stroke-dasharray=${block.marked ? `${width * 2} ${width}` : 'none'}
      />
    </g>
  `;
}

/**
 * A block's label, on its band where `placeLineLabel` puts it. `view` is the
 * part of the image on screen; a block outside it gets no label.
 */
export function renderBlockLabel(
  block: BlockDrawing,
  size: BlockSymbolSize,
  view: Rect,
  highlighted = false
): SVGTemplateResult | typeof nothing {
  const box = {
    width: estimateLabelWidthPx(block.label, size.labelPx) + size.labelPx * 0.6,
    height: size.labelPx * 1.4,
  };
  const placement = placeLineLabel(block.points, box, view);
  if (!placement) return nothing;
  const { at, degrees } = placement;
  return svg`
    <g
      class="block-label ${block.marked ? 'marked' : ''} ${highlighted ? HIGHLIGHT_CLASS : ''}"
      transform="translate(${at.x}, ${at.y}) rotate(${degrees})"
    >
      <rect
        x=${-box.width / 2}
        y=${-box.height / 2}
        width=${box.width}
        height=${box.height}
        rx=${size.labelPx * 0.3}
      />
      <text text-anchor="middle" dominant-baseline="central" font-size=${size.labelPx}>${block.label}</text>
    </g>
  `;
}

/** The block tool's first end. */
export function renderPendingBlock(at: Point, size: BlockSymbolSize): SVGTemplateResult {
  return svg`<g class="block-pending">
    <circle cx=${at.x} cy=${at.y} r=${size.dotPx / 2} stroke-width=${size.strokePx / 2} />
  </g>`;
}
