import { describe, it, expect } from 'vitest';
import type { Point } from '@rails49/r49';
import { placeLineLabel } from '../src/lineLabel.js';

const view = { x: 0, y: 0, width: 1920, height: 1080 };
const box = { width: 260, height: 50 };

/** The points at `pairs` of x and y. */
const line = (...pairs: [number, number][]): Point[] => pairs.map(([x, y]) => ({ x, y }));

function expectPlaced(points: readonly Point[], within: typeof view, x: number, y: number, degrees: number) {
  const placed = placeLineLabel(points, box, within)!;
  expect(placed.at.x).toBeCloseTo(x);
  expect(placed.at.y).toBeCloseTo(y);
  expect(placed.degrees).toBeCloseTo(degrees);
}

describe('placeLineLabel', () => {
  it('sits at half the distance along unevenly spaced points', () => {
    expectPlaced(line([100, 500], [110, 500], [120, 500], [900, 500]), view, 500, 500, 0);
  });

  it('follows a steep line, whichever way it runs', () => {
    expectPlaced(line([900, 300], [1200, 700]), view, 1050, 500, 53.13);
    expectPlaced(line([1200, 700], [900, 300]), view, 1050, 500, 53.13);
  });

  it('is not upside down on a line drawn right to left', () => {
    expectPlaced(line([900, 500], [100, 500]), view, 500, 500, 0);
  });

  it('reads upwards on a vertical line, whichever way it runs', () => {
    expectPlaced(line([500, 200], [500, 800]), view, 500, 500, -90);
    expectPlaced(line([500, 800], [500, 200]), view, 500, 500, -90);
  });

  it('sits at the middle of the stretch in view', () => {
    const zoomed = { x: 1000, y: 200, width: 1000, height: 600 };
    expectPlaced(line([0, 500], [1600, 500]), zoomed, 1300, 500, 0);
  });

  it('sits on the longest of several stretches in view', () => {
    const zoomed = { x: 0, y: 0, width: 1000, height: 1000 };
    expectPlaced(line([600, 100], [1200, 100], [1200, 500], [100, 500]), zoomed, 550, 500, 0);
  });

  it('moves straight inward from an edge, just far enough to fit', () => {
    expectPlaced(line([200, 5], [800, 5]), view, 500, 25, 0);
    expectPlaced(line([200, 1075], [800, 1075]), view, 500, 1055, 0);
    expectPlaced(line([5, 200], [5, 800]), view, 25, 500, -90);
  });

  it('stays centred where it cannot fit', () => {
    const narrow = { x: 0, y: 0, width: 200, height: 1000 };
    expectPlaced(line([0, 5], [200, 5]), narrow, 100, 5, 0);
  });

  it('labels a line whose two ends are one point', () => {
    expectPlaced(line([500, 500], [500, 500]), view, 500, 500, 0);
  });

  it('is null for a line out of view', () => {
    expect(placeLineLabel(line([0, 500], [900, 500]), box, { x: 1000, y: 0, width: 900, height: 900 })).toBeNull();
  });
});
