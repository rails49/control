import type { CarLabel, ExclusionZone, Image, ManifestData, Point, ReferencePoint, Sensor, Track, WorldPoint } from '@rails49/r49';
import type { Refusal } from './trackFit.js';
import type { HitScene, HitTolerance } from './geometry.js';
import { DEFAULT_GRAB_RADIUS_SCREEN_PX } from './geometry.js';
import type { HistoryTarget } from './history.js';
import type { BlockEnd } from './block.js';

/**
 * What the car, track and zone tools share: a chain, where each click adds one
 * segment (`docs/UI.md` § Chaining).
 */

/**
 * What a click needs from the editor, or a notice to show. `none` for a click
 * that wrote, or did nothing.
 */
export type ClickResult =
  | { readonly kind: 'none' }
  | { readonly kind: 'notice'; readonly message: string }
  | { readonly kind: 'place-reference-point'; readonly px: Point }
  | {
      readonly kind: 'edit-reference-point';
      readonly index: number;
      readonly px: Point;
      readonly world: WorldPoint;
    }
  | { readonly kind: 'edit-sensor'; readonly id: string; readonly name: string | null }
  /** `ends[0]` is the block's end `A`. `name` is the one offered, or null. */
  | { readonly kind: 'name-block'; readonly ends: readonly [BlockEnd, BlockEnd]; readonly name: string | null };

export const NONE: ClickResult = { kind: 'none' };

export const NO_TRACK = 'No track here — sensors and cars sit on a track.';

export const NO_TRACK_NOTICE: ClickResult = { kind: 'notice', message: NO_TRACK };

/** A live chain as the editor draws it. `end` is the dot the next segment starts from. */
export type ChainView =
  | { readonly tool: 'car'; readonly end: Point }
  | {
      readonly tool: 'track';
      readonly end: Point;
      /**
       * The track the chain writes, which `trace` is drawn in place of; null
       * before the second click of a new line.
       */
      readonly line: number | null;
      /**
       * The line in the order traced, with no nodes before the second click of a
       * new line. A straight mark on its last click asks for the next gap to be
       * straight.
       */
      readonly trace: Track;
    }
  | {
      readonly tool: 'zone';
      readonly end: Point;
      /**
       * The exclusion zone the chain writes, which `points` is drawn in place
       * of; null before the third click.
       */
      readonly zone: number | null;
      /** In the order clicked. */
      readonly points: readonly Point[];
    };

export interface Chain {
  readonly tool: 'car' | 'track' | 'zone';
  view(): ChainView;
  /** Whether nothing it wrote is still in the manifest. */
  atStart(): boolean;
  /**
   * Adds the segment a click at `at` makes, or says why it adds none. A click
   * within the grab radius of the last dot adds nothing.
   */
  extend(at: Point, scale: number): Promise<ClickResult>;
  /**
   * Brings the chain in step with the manifest, which an undo or a drag can
   * change under it. False once it cannot go on.
   */
  settle(): boolean;
}

export type ChainHit =
  /** A chain starts or goes on from there. */
  | { readonly kind: 'chain'; readonly chain: Chain }
  /** The click edits, or is refused, and starts no chain. */
  | { readonly kind: 'edit'; readonly run: () => Promise<ClickResult> };

/** What a chain tool reads and writes through the session. */
export interface ChainContext {
  manifest(): ManifestData;
  images(): Image[];
  /** The image on screen. */
  image(): Image | undefined;
  scene(): HitScene;
  /** `at` on the nearest track, in whole pixels, or null when none is near enough. */
  snap(at: Point): Point | null;
  record(label: string, target: HistoryTarget, mutate: () => void): Promise<void>;
  /**
   * Says the click or edit was refused, and why: a toast, and the track tool's
   * hint until the next one.
   */
  refuse(reason: Refusal): void;
  /** Shows a toast: what to do instead of a click that did nothing. */
  notify(message: string): void;
  /** Tells the listeners the chain changed where it wrote nothing. */
  changed(): void;
  writeLayout(changes: {
    calibrationPoints?: readonly ReferencePoint[];
    sensors?: readonly Sensor[];
    tracks?: readonly Track[];
    zones?: readonly ExclusionZone[];
  }): void;
  writeImage(filename: string, changes: { labels?: readonly CarLabel[] }): void;
}

/**
 * A chain tool's half of a click with no chain live, or null when nothing of
 * its own is under `at` and the session asks the other objects.
 */
export type ChainTool = (ctx: ChainContext, at: Point, scale: number) => ChainHit | null;

/** `scale` is image pixels per screen pixel, from the pointer event. */
export function grab(scale: number): HitTolerance {
  return { screenPx: DEFAULT_GRAB_RADIUS_SCREEN_PX, imagePxPerScreenPx: scale };
}

/** The grab radius in image pixels. */
export function grabRadius(scale: number): number {
  return DEFAULT_GRAB_RADIUS_SCREEN_PX * scale;
}

export function pixel(at: Point): Point {
  return { x: Math.round(at.x), y: Math.round(at.y) };
}
