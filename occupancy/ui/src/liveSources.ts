/** The live view's sources (`docs/UI.md` § Frames and results come from sources). */

import type { Detection, Frame } from './detection.js';
import type { ReferencePoint, Sensor, Track } from '@rails49/r49';
import type { LiveDetails } from './liveContract.js';
import type { SensorState } from './occupancy.js';

/**
 * What an occupancy service sent beyond L0 and L1: `LIVE.md`'s optional fields,
 * with each sensor's patch as an object URL. The source owns the URLs, and
 * releases them when its next answer arrives and when it stops.
 */
export interface ServiceDetails extends Omit<LiveDetails, 'patches'> {
  /** By sensor id. Absent where the service sent no `patches`. */
  readonly patches?: ReadonlyMap<string, string>;
}

/** One turn of the loop. `width` and `height` are the size the picture decoded at, in its own pixels. */
export interface SourceFrame {
  /**
   * Not to be read on a turn that is not {@link fresh}: it is then the picture
   * already shown, or an empty image before the first.
   */
  readonly source: CanvasImageSource;
  readonly width: number;
  readonly height: number;
  /**
   * The object URL `rr-viewer` shows. Absent on a turn with no new picture. The
   * source owns it and releases it.
   */
  readonly src?: string;
  /**
   * False on a turn with no new picture: the view keeps the one on screen and
   * takes the answers that came with the turn. Absent means true.
   */
  readonly fresh?: boolean;
}

export interface FrameSource {
  start(): Promise<void>;
  /** A `next()` already waited for resolves `null`. */
  stop(): void;
  /**
   * The next turn, or `null` after {@link stop}, which ends the loop. It paces
   * the loop: a source with nothing new waits, or gives a turn that is not
   * {@link SourceFrame.fresh}.
   */
  next(): Promise<SourceFrame | null>;
}

export interface FrameResult {
  /** L0. Empty when a model found nothing, and absent when the source has no L0 to give. */
  readonly detections?: readonly Detection[];
  /** L1 by sensor id, with an entry for every sensor of the source's layout. */
  readonly sensorStates: ReadonlyMap<string, SensorState>;
  /** What to tell the user until the next answer. Absent when there is nothing to say. */
  readonly notice?: string;
  /** Absent from a failed answer. */
  readonly details?: ServiceDetails;
}

/**
 * The layout a source's answers are about: the service's own, not that of the
 * archive open in the editor. Positions are in {@link resolution} pixels.
 */
export interface SourceLayout {
  readonly sensors: readonly Sensor[];
  readonly resolution: Frame;
  /** Null where the layout is not calibrated. */
  readonly dpt: number | null;
  readonly tracks: readonly Track[];
  readonly calibrationPoints: readonly ReferencePoint[];
}

export interface ResultSource {
  /**
   * Resolves to why the source cannot answer, as the message to show, or `null`
   * when it can. After a {@link close} it starts a new session.
   */
  open(): Promise<string | null>;
  close(): void;
  /** Never rejects: for a frame that fails, every sensor reads `unknown`. */
  resultFor(frame: SourceFrame): Promise<FrameResult>;
  /**
   * Null or absent before the source has one, and then nothing is drawn in its
   * place. Read again with every frame: the source re-reads the service's
   * manifest when the event stream reconnects.
   */
  readonly layout?: SourceLayout | null;
  /** Whether to ask for each sensor's patch, from the next request on. */
  setPatches?(on: boolean): void;
}

/** An occupancy service is both, as one object. */
export interface LiveSources {
  readonly frames: FrameSource;
  readonly results: ResultSource;
}
