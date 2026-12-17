import type { Point } from '@rails49/r49';
import type { Rect, Size } from './geometry.js';
import { drawnLength } from './track.js';

/** Where a label on a line is centred, and its turn in degrees, clockwise on screen. */
export interface LineLabelPlacement {
  readonly at: Point;
  /** At least -90 and less than 90, so the text is never upside down. */
  readonly degrees: number;
}

/**
 * Centres a label of `box` on the line through `points`, halfway along its
 * longest stretch inside `view` and turned to the line there. A label that would
 * cross an edge of `view` moves straight inward until it fits; one that cannot
 * fit stays on the line. Null where none of the line is inside `view`.
 */
export function placeLineLabel(points: readonly Point[], box: Size, view: Rect): LineLabelPlacement | null {
  const stretches = stretchesInside(points, view);
  if (stretches.length === 0) return null;
  const longest = stretches.reduce((best, next) => (drawnLength(next) > drawnLength(best) ? next : best));
  const { at, degrees } = halfwayAlong(longest);
  return { at: movedInside(at, degrees, box, view), degrees };
}

/** The stretches of the line through `points` that lie inside `view`, each a line of its own. */
function stretchesInside(points: readonly Point[], view: Rect): Point[][] {
  const stretches: Point[][] = [];
  let joined = false;
  for (const [i, b] of points.slice(1).entries()) {
    const a = points[i];
    const span = spanInside(a, b, view);
    if (span) {
      const end = between(a, b, span.to);
      if (joined) stretches[stretches.length - 1].push(end);
      else stretches.push([between(a, b, span.from), end]);
    }
    joined = span?.to === 1;
  }
  return stretches;
}

/** The fractions of the way from `a` to `b` between which it is inside `view`, or null where it never is. */
function spanInside(a: Point, b: Point, view: Rect): { from: number; to: number } | null {
  let from = 0;
  let to = 1;
  for (const [start, delta, low, high] of [
    [a.x, b.x - a.x, view.x, view.x + view.width],
    [a.y, b.y - a.y, view.y, view.y + view.height],
  ]) {
    if (delta === 0) {
      if (start < low || start > high) return null;
      continue;
    }
    const atLow = (low - start) / delta;
    const atHigh = (high - start) / delta;
    from = Math.max(from, Math.min(atLow, atHigh));
    to = Math.min(to, Math.max(atLow, atHigh));
  }
  return from <= to ? { from, to } : null;
}

function between(a: Point, b: Point, t: number): Point {
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
}

function halfwayAlong(points: readonly Point[]): LineLabelPlacement {
  let left = drawnLength(points) / 2;
  for (const [i, b] of points.slice(1).entries()) {
    const a = points[i];
    const length = Math.hypot(b.x - a.x, b.y - a.y);
    if (length > 0 && left <= length) return { at: between(a, b, left / length), degrees: uprightDegrees(a, b) };
    left -= length;
  }
  return { at: points[0], degrees: 0 };
}

/** The direction of the line through `a` and `b`, whichever way round keeps text on it upright. */
function uprightDegrees(a: Point, b: Point): number {
  const degrees = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
  if (degrees >= 90) return degrees - 180;
  return degrees < -90 ? degrees + 180 : degrees;
}

function movedInside(at: Point, degrees: number, box: Size, view: Rect): Point {
  const cos = Math.cos((degrees * Math.PI) / 180);
  const sin = Math.abs(Math.sin((degrees * Math.PI) / 180));
  const width = box.width * cos + box.height * sin;
  const height = box.width * sin + box.height * cos;
  if (width > view.width || height > view.height) return at;
  return {
    x: clamp(at.x, view.x + width / 2, view.x + view.width - width / 2),
    y: clamp(at.y, view.y + height / 2, view.y + view.height - height / 2),
  };
}

function clamp(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(value, high));
}
