import { css } from "lit";

/**
 * The speed graph (`tc-speed-graph`): the drawing the width of its box, and
 * under it the three times and a key: a short stroke in each line's colour.
 * The colours are the Shoelace theme's that look links: the speed in the
 * primary blue, the speed asked in grey, the speed with no full-power limit
 * in green.
 */
export const speedGraphStyles = css`
  :host {
    display: block;
    --speed: var(--sl-color-primary-600);
    --asked: var(--sl-color-neutral-400);
    --free: var(--sl-color-success-500);
  }

  svg {
    display: block;
    width: 100%;
    height: auto;
  }

  polyline {
    fill: none;
    stroke-linejoin: round;
  }

  polyline.speed {
    stroke: var(--speed);
    stroke-width: 3;
  }

  polyline.free {
    stroke: var(--free);
    stroke-width: 2;
  }

  polyline.asked {
    stroke: var(--asked);
    stroke-width: 1.5;
  }

  line.grid {
    stroke: var(--sl-color-neutral-200);
    stroke-width: 1;
  }

  text {
    fill: var(--sl-color-neutral-600);
    font-size: 12px;
  }

  text.speed {
    text-anchor: end;
  }

  text.time {
    text-anchor: middle;
  }

  dl {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 24px;
    margin: 8px 0 0;
  }

  dl div {
    display: flex;
    align-items: baseline;
    gap: 6px;
  }

  .key dt::before {
    content: "";
    display: inline-block;
    width: 16px;
    margin-right: 6px;
    vertical-align: middle;
    border-top: 3px solid var(--line);
  }

  dd {
    margin: 0;
    font-weight: var(--sl-font-weight-semibold);
    font-variant-numeric: tabular-nums;
  }

  .key.speed {
    --line: var(--speed);
  }

  .key.free {
    --line: var(--free);
  }

  .key.asked {
    --line: var(--asked);
  }
`;
