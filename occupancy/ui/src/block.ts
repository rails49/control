import { blockLength, getDPT, nearestOnTrack } from '@rails49/r49';
import type { Block, BlockLengthReason, ManifestData, Point, Sensor } from '@rails49/r49';
import { trackWidthPx } from './geometry.js';
import { sensorId, sensorIdRefusal } from './sensorId.js';
import { SNAP_TRACK_WIDTHS, wayAlong } from './track.js';

/**
 * Blocks in Setup: a block is a name in the archive's list, and its two sensors
 * are `<name>.A` and `<name>.B` on one track (`docs/UI.md` § What the editor
 * builds).
 */

/**
 * One end of a block the block tool was clicked for. `sensor` is the sensor it
 * is, or null for a place on a track where one is made.
 */
export interface BlockEnd {
  readonly at: Point;
  readonly sensor: string | null;
}

export function blockSensorIds(name: string): readonly [string, string] {
  return [`${name}.A`, `${name}.B`];
}

export const BLOCK_REFUSALS: Readonly<Record<BlockLengthReason, string>> = {
  'not-calibrated': 'No block without a calibration: a block’s length is measured in mm.',
  'not-on-one-track': 'The two ends are not on one track: a block’s length is measured along one track.',
};

/** The notice for block `name`, taken off the list by an edit that did not name it. */
export function blockLeftNotice(name: string): string {
  const [a, b] = blockSensorIds(name);
  return `Block ${name} is off the list: a block needs both its sensors, ${a} and ${b}.`;
}

/** The name a typed string means: trimmed, as a sensor id is. */
export function blockName(text: string): string {
  return sensorId(text);
}

/** `x` for two sensors `x.A` and `x.B`, in that order, or null. */
export function pairName(a: string | null, b: string | null): string | null {
  if (!a?.endsWith('.A')) return null;
  const name = a.slice(0, -2);
  return b === blockSensorIds(name)[1] ? name : null;
}

/**
 * Why `text` cannot name a block, or null when it can. `taken` is every sensor
 * id in the layout but the block's own ends'.
 */
export function blockNameRefusal(text: string, taken: readonly string[]): string | null {
  const name = blockName(text);
  if (name === '') return 'A name is required — the block’s sensors are named after it.';
  const refusal = sensorIdRefusal(name, { current: null, taken: [] });
  if (refusal !== null) return refusal;
  const id = blockSensorIds(name).find(id => taken.includes(id));
  return id === undefined ? null : `Another sensor in this layout already has the id ${id}.`;
}

export interface BlockView {
  readonly name: string;
  /** From end `A` to end `B`: along its track, or straight with no length. */
  readonly points: readonly Point[];
  /** In whole mm at the reference height, or null when there is none. */
  readonly lengthMm: number | null;
  /** Why it has no length, or null when it has one. */
  readonly reason: BlockLengthReason | null;
}

/**
 * Each of `blocks` as Setup draws it. Both sensors of each must be in
 * `sensors`. On a closed track a block runs the shorter way round, as
 * `distanceAlong` measures it.
 */
export function blockViews(manifest: ManifestData, sensors: readonly Sensor[], blocks: readonly Block[]): BlockView[] {
  const tracks = manifest.layout.tracks ?? [];
  return blocks.map(({ name }) => {
    const [a, b] = blockSensorIds(name).map(id => sensors.find(sensor => sensor.id === id)!);
    const length = blockLength(manifest, a, b);
    if (typeof length === 'string') return { name, points: [point(a), point(b)], lengthMm: null, reason: length };
    const onA = nearestOnTrack(tracks, a)!;
    const onB = nearestOnTrack(tracks, b)!;
    const closedPx = SNAP_TRACK_WIDTHS * trackWidthPx(getDPT(manifest)!);
    const points = wayAlong(tracks[onA.track].nodes, onA.along, onB.along, closedPx);
    return { name, points, lengthMm: length, reason: null };
  });
}

function point(p: Point): Point {
  return { x: p.x, y: p.y };
}

const NO_LENGTH: Readonly<Record<BlockLengthReason, string>> = {
  'not-calibrated': 'no calibration',
  'not-on-one-track': 'not on one track',
};

export function blockLabel(block: BlockView): string {
  return block.reason === null ? `${block.name}: ${block.lengthMm} mm` : `${block.name}: no length, ${NO_LENGTH[block.reason]}`;
}
