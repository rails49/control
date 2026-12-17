/**
 * The queue of findings for the open archive: the places where a run's models
 * and the labels disagree, worst first. Its rules are in `docs/UI.md` § The
 * editor steps through a findings file.
 */

import { getDPT, inExclusionZone, spansOutsideZones } from '@rails49/r49';
import type { CarLabel, ExclusionZone, Image, ManifestData, Point } from '@rails49/r49';
import type { Detection, Frame } from './detection.js';
import { polygonIoU } from './detection.js';
import {
  KIND_COLOR,
  KIND_LABEL,
  MATCH_IOU,
  boundsAround,
  describeFinding,
  diagnoseImage,
  findingBounds,
  normalizedBoxCorners,
} from './diagnostics.js';
import type { Finding, FindingKind } from './diagnostics.js';
import type { Predictions, ScoredPosition, ScoredPositions, ScoredTrack } from './findingsFiles.js';
import type { EditSession } from './editSession.js';
import { carCorners, carCovering, carWidthPx } from './geometry.js';
import type { Rect } from './geometry.js';

/** The detector's kinds of finding. A duplicate is not one. */
export type DetectorFindingKind = Extract<FindingKind, 'missed' | 'phantom' | 'pose-off'>;

export interface DetectorFinding {
  readonly model: 'detector';
  readonly kind: DetectorFindingKind;
  readonly filename: string;
  /**
   * In 0 to 1, higher first. The box's confidence, or for a miss 1 minus the
   * highest confidence of any box on the label, taken as the file's floor where
   * none is.
   */
  readonly score: number;
  /** The matcher's result. Its label is cut as {@link labelsOutsideZones} cuts it. */
  readonly match: Finding;
  /** Which of its car's parts outside the exclusion zones the label is, from 0. 0 for a phantom. */
  readonly part: number;
}

export type ClassifierFindingKind = 'false-clear' | 'false-occupied';

/**
 * Consecutive positions on one track where the classifier's score and the label
 * the run derived disagree the same way.
 */
export interface ClassifierFinding {
  readonly model: 'classifier';
  /**
   * A false clear is an occupied position scored below the file's threshold, a
   * false occupied a clear one scored at or above it.
   */
  readonly kind: ClassifierFindingKind;
  readonly filename: string;
  /**
   * In 0 to 1, higher first: the distance of the worst position's score from
   * its label, 1 for occupied and 0 for clear.
   */
  readonly score: number;
  /** The track's index in the layout's `tracks`. */
  readonly track: number;
  /** From the file, in order along the track. */
  readonly positions: readonly ScoredPosition[];
  /**
   * The image's car labels whose box held one of the positions when the queue
   * was made. {@link strike} compares them.
   */
  readonly labels: readonly CarLabel[];
}

export type QueuedFinding = DetectorFinding | ClassifierFinding;

export const FINDING_LABEL: Readonly<Record<QueuedFinding['kind'], string>> = {
  missed: KIND_LABEL.missed,
  phantom: KIND_LABEL.phantom,
  'pose-off': KIND_LABEL['pose-off'],
  'false-clear': 'False clear',
  'false-occupied': 'False occupied',
};

export const FINDING_COLOR: Readonly<Record<QueuedFinding['kind'], string>> = {
  missed: KIND_COLOR.missed,
  phantom: KIND_COLOR.phantom,
  'pose-off': KIND_COLOR['pose-off'],
  'false-clear': KIND_COLOR.missed,
  'false-occupied': KIND_COLOR.phantom,
};

export function describeQueuedFinding(finding: QueuedFinding): string {
  if (finding.model === 'detector') return describeFinding(finding.match);
  const count = finding.positions.length;
  const positions = count === 1 ? '1 position' : `${count} positions`;
  return finding.kind === 'false-clear'
    ? `Scored clear where the labels say occupied — ${positions}`
    : `Scored occupied where the labels say clear — ${positions}`;
}

/** The part of the image to zoom to for a finding. */
export function queuedFindingBounds(finding: QueuedFinding, dpt: number, frame: Frame): Rect {
  if (finding.model === 'detector') return findingBounds(finding.match, dpt, frame);
  return boundsAround(finding.positions.map(position => position.point), dpt, frame);
}

/** One image's findings, in order of score. */
export interface QueuedImage {
  readonly filename: string;
  readonly findings: readonly QueuedFinding[];
}

export interface FindingsQueue {
  /** Images with findings, in order of their highest-scoring finding. */
  readonly images: readonly QueuedImage[];
  /** Entries of the predictions file for other archives. */
  readonly predictionsElsewhere: number;
  /** Entries of the scored-positions file for other archives. */
  readonly scoredPositionsElsewhere: number;
  /** Findings a checked point covers, left out of `images`. */
  readonly hiddenByChecked: number;
  /** The classifier findings among them. {@link strike} compares them too. */
  readonly hiddenStretches: readonly ClassifierFinding[];
}

export interface FindingsFiles {
  readonly predictions: Predictions | null;
  readonly scoredPositions: ScoredPositions | null;
}

/**
 * A row of the statistics table, picked: the classifier findings it counts. A
 * field left out does not narrow.
 */
export interface RowFilter {
  /** The ids of the row's archives. */
  readonly archives?: readonly string[];
  /** The track's index in the layout. */
  readonly track?: number;
  /** The class of the nearest car. */
  readonly carClass?: string;
  /** As {@link endStep} gives it. */
  readonly endStep?: number;
}

/** `endG`, a distance in gauges to the nearest car end, in half-gauge steps. */
export function endStep(endG: number): number {
  return Math.floor(endG * 2);
}

function inRow(row: RowFilter, id: string, finding: Pick<ClassifierFinding, 'track' | 'positions'>): boolean {
  if (row.archives && !row.archives.includes(id)) return false;
  if (row.track !== undefined && row.track !== finding.track) return false;
  return finding.positions.some(
    position =>
      (row.carClass === undefined || position.carClass === row.carClass) &&
      (row.endStep === undefined || (position.endG !== null && endStep(position.endG) === row.endStep))
  );
}

/**
 * The queue for the archive of `manifest` and `images`. It has no findings
 * where DPT does not resolve.
 *
 * @param struck Keys of classifier findings to leave out, from {@link strike}.
 * @param row The row of the statistics table picked, or `null`. With one, the
 *   queue holds only the classifier findings it counts.
 */
export function findingsQueue(
  manifest: ManifestData,
  images: readonly Image[],
  files: FindingsFiles,
  struck: ReadonlySet<string> = new Set(),
  row: RowFilter | null = null
): FindingsQueue {
  const ofArchive = <T extends { readonly archive: string }>(entries: readonly T[] = []) =>
    entries.filter(entry => entry.archive === manifest.id);
  const predicted = ofArchive(files.predictions?.images);
  const scored = ofArchive(files.scoredPositions?.images);
  const predictionsElsewhere = (files.predictions?.images.length ?? 0) - predicted.length;
  const scoredPositionsElsewhere =
    (files.scoredPositions?.images.length ?? 0) - scored.length;
  const dpt = getDPT(manifest);
  if (dpt === null) {
    return {
      images: [],
      predictionsElsewhere,
      scoredPositionsElsewhere,
      hiddenByChecked: 0,
      hiddenStretches: [],
    };
  }

  const imageOf = new Map(images.map(image => [image.filename, image]));
  const patchPx = (files.scoredPositions?.patch.acrossG ?? 0) * dpt;
  const findingsOf = new Map<string, QueuedFinding[]>();
  let hiddenByChecked = 0;
  const hiddenStretches: ClassifierFinding[] = [];
  const add = (finding: QueuedFinding) => {
    const checked = imageOf.get(finding.filename)?.checked ?? [];
    if (checked.some(point => covers(point, finding, dpt, patchPx))) {
      hiddenByChecked++;
      if (finding.model === 'classifier') hiddenStretches.push(finding);
      return;
    }
    const findings = findingsOf.get(finding.filename);
    if (findings) findings.push(finding);
    else findingsOf.set(finding.filename, [finding]);
  };
  const zones = manifest.layout.exclusion_zones ?? [];
  if (files.predictions && row === null) {
    detectorFindings(files.predictions, predicted, imageOf, dpt, zones)
      .filter(finding => finding.kind !== 'phantom' || !inExclusionZone(zones, findingCentre(finding)))
      .forEach(add);
  }
  if (files.scoredPositions) {
    for (const entry of scored) {
      const image = imageOf.get(entry.filename);
      if (!image) continue;
      const tracks = entry.tracks.map(({ track, positions }) => ({
        track,
        positions: positions.filter(position => !inExclusionZone(zones, position.point)),
      }));
      for (const finding of classifierFindings(files.scoredPositions.threshold, tracks)) {
        const found = { ...finding, filename: image.filename };
        if (struck.has(stretchKey(found))) continue;
        if (row !== null && !inRow(row, manifest.id, found)) continue;
        add({ ...found, labels: labelsUnder(found, image.labels, dpt) });
      }
    }
  }

  const queued: QueuedImage[] = [...findingsOf].map(([filename, findings]) => ({
    filename,
    findings: findings.sort((a, b) => b.score - a.score),
  }));
  queued.sort((a, b) => b.findings[0].score - a.findings[0].score);
  return {
    images: queued,
    predictionsElsewhere,
    scoredPositionsElsewhere,
    hiddenByChecked,
    hiddenStretches,
  };
}

/**
 * Whether a checked point at `point` covers `finding`. `patchPx` is the width
 * of the classifier's patch across the track.
 */
function covers(point: Point, finding: QueuedFinding, dpt: number, patchPx: number): boolean {
  if (finding.model === 'classifier') {
    return finding.positions.some(
      position => Math.hypot(position.point.x - point.x, position.point.y - point.y) <= patchPx
    );
  }
  const { label, detection } = finding.match;
  if (finding.kind === 'phantom') return inBox(point, detection!);
  return inLabel(point, label!, dpt);
}

function inLabel(point: Point, label: CarLabel, dpt: number): boolean {
  return carCovering({ cars: [label], sensors: [], calibrationPoints: [], dpt }, point) !== null;
}

/** Whether `point` lies in `box` at the width the model gave, boundary inside. */
function inBox(point: Point, box: Detection): boolean {
  const dx = point.x - box.centre.x;
  const dy = point.y - box.centre.y;
  const along = dx * Math.cos(box.angle) + dy * Math.sin(box.angle);
  const across = -dx * Math.sin(box.angle) + dy * Math.cos(box.angle);
  return Math.abs(along) <= box.length / 2 && Math.abs(across) <= box.width / 2;
}

/**
 * The centre of the finding's label or box, or the middle position of its
 * stretch. A checked point there covers the finding.
 */
function findingCentre(finding: QueuedFinding): Point {
  if (finding.model === 'classifier') {
    return finding.positions[Math.floor(finding.positions.length / 2)].point;
  }
  if (finding.kind === 'phantom') return finding.match.detection!.centre;
  const { p0, p1 } = finding.match.label!;
  return { x: (p0.x + p1.x) / 2, y: (p0.y + p1.y) / 2 };
}

/**
 * Each label's parts outside `zones`, each a label with the whole one's id. `dropped`
 * holds the parts a zone cut that are shorter than the car width at `dpt`.
 */
function labelsOutsideZones(
  labels: readonly CarLabel[],
  zones: readonly ExclusionZone[],
  dpt: number
): { kept: CarLabel[]; dropped: CarLabel[] } {
  const kept: CarLabel[] = [];
  const dropped: CarLabel[] = [];
  for (const label of labels) {
    for (const { p0, p1 } of spansOutsideZones(zones, label.p0, label.p1)) {
      const part = { ...label, p0, p1 };
      const cut = labelValue(part) !== labelValue(label);
      const short = Math.hypot(p1.x - p0.x, p1.y - p0.y) < carWidthPx(dpt);
      (cut && short ? dropped : kept).push(part);
    }
  }
  return { kept, dropped };
}

function detectorFindings(
  predictions: Predictions,
  entries: Predictions['images'],
  imageOf: ReadonlyMap<string, Image>,
  dpt: number,
  zones: readonly ExclusionZone[]
): DetectorFinding[] {
  const findings: DetectorFinding[] = [];
  for (const entry of entries) {
    const image = imageOf.get(entry.filename);
    if (!image) continue;
    const { kept: labels, dropped } = labelsOutsideZones(image.labels, zones, dpt);
    const diagnosed = diagnoseImage({
      filename: image.filename,
      labeledComplete: image.labeled_complete,
      labels,
      detections: entry.boxes.filter(box => box.confidence >= predictions.confidenceThreshold),
      dpt,
    });
    for (const match of diagnosed.findings) {
      if (match.kind !== 'missed' && match.kind !== 'phantom' && match.kind !== 'pose-off') continue;
      if (match.kind === 'phantom' && dropped.some(part => inLabel(match.detection!.centre, part, dpt))) continue;
      const score =
        match.kind === 'missed'
          ? 1 - highestOn(match.label!, entry.boxes, dpt, predictions.confidenceFloor)
          : match.detection!.confidence;
      const part = match.label ? labels.filter(({ id }) => id === match.label!.id).indexOf(match.label) : 0;
      findings.push({ model: 'detector', kind: match.kind, filename: image.filename, score, match, part });
    }
  }
  return findings;
}

/**
 * The stretches on one image's tracks. A stretch ends at a gap in `alongG`, at
 * a position that agrees, and at a change of kind.
 */
function classifierFindings(
  threshold: number,
  tracks: readonly ScoredTrack[]
):Omit<ClassifierFinding, 'filename' | 'labels'>[] {
  const findings: Omit<ClassifierFinding, 'filename' | 'labels'>[] = [];
  for (const { track, positions } of tracks) {
    let stretch: ScoredPosition[] = [];
    let kind: ClassifierFindingKind | null = null;
    const close = () => {
      if (kind === null) return;
      const distances = stretch.map(p => (p.label === 'occupied' ? 1 - p.score : p.score));
      findings.push({
        model: 'classifier',
        kind,
        score: Math.max(...distances),
        track,
        positions: stretch,
      });
    };
    for (const position of positions) {
      const called = position.score >= threshold ? 'occupied' : 'clear';
      const next: ClassifierFindingKind | null =
        called === position.label
          ? null
          : position.label === 'occupied'
            ? 'false-clear'
            : 'false-occupied';
      const last = stretch[stretch.length - 1];
      if (next !== null && next === kind && last.alongG + 1 === position.alongG) {
        stretch.push(position);
        continue;
      }
      close();
      kind = next;
      stretch = [position];
    }
    close();
  }
  return findings;
}

/** Names a classifier finding across queues: its image, its track and where the stretch starts. */
function stretchKey(finding: Pick<ClassifierFinding, 'filename' | 'track' | 'positions'>): string {
  return JSON.stringify([finding.filename, finding.track, finding.positions[0].alongG]);
}

function labelsUnder(
  finding: Pick<ClassifierFinding, 'positions'>,
  labels: readonly CarLabel[],
  dpt: number
): CarLabel[] {
  return labels.filter(label =>
    finding.positions.some(position => inLabel(position.point, label, dpt))
  );
}

/** The fields of a label whose change strikes a finding, to compare by value. */
function labelValue(label: CarLabel): string {
  return JSON.stringify([label.id, label.class, label.p0.x, label.p0.y, label.p1.x, label.p1.y]);
}

/**
 * `struck` with the keys of `queue`'s classifier findings added, hidden ones
 * too, whose labels changed in `images`. A struck finding stays struck even
 * once the label is back, since the file's scores are not computed again.
 */
function strike(
  queue: FindingsQueue,
  manifest: ManifestData,
  images: readonly Image[],
  struck: ReadonlySet<string> = new Set()
): Set<string> {
  const result = new Set(struck);
  const dpt = getDPT(manifest);
  if (dpt === null) return result;
  const labelsOf = new Map(images.map(image => [image.filename, image.labels]));
  const findings = [...queue.images.flatMap(image => image.findings), ...queue.hiddenStretches];
  for (const finding of findings) {
    if (finding.model !== 'classifier') continue;
    const labels = labelsOf.get(finding.filename);
    if (!labels) continue;
    const before = finding.labels.map(labelValue).sort().join();
    const now = labelsUnder(finding, labels, dpt).map(labelValue).sort().join();
    if (before !== now) result.add(stretchKey(finding));
  }
  return result;
}

/** The highest confidence of a box the matcher would pair with `label`, or `floor`. */
function highestOn(
  label: CarLabel,
  boxes: readonly Detection[],
  dpt: number,
  floor: number
): number {
  const corners = carCorners(label.p0, label.p1, dpt);
  let highest = floor;
  for (const box of boxes) {
    if (polygonIoU(normalizedBoxCorners(box, dpt), corners) < MATCH_IOU) continue;
    highest = Math.max(highest, box.confidence);
  }
  return highest;
}

/**
 * Where the editor is in a queue. `finding` is the index of the image's current
 * one, and `rank` the index the image holds, or last held, in the queue's
 * images.
 */
export interface QueuePlace {
  readonly filename: string;
  readonly finding: number;
  readonly rank: number;
}

/**
 * The place for the image on screen, after the queue or the image changed. The
 * same image keeps its finding, down to its last one, and another starts at its
 * first. An image outside the queue keeps the rank the place had.
 */
function settle(
  queue: FindingsQueue,
  filename: string | null,
  place: QueuePlace | null
): QueuePlace | null {
  if (filename === null) return null;
  const rank = queue.images.findIndex(image => image.filename === filename);
  if (rank < 0) return { filename, finding: 0, rank: place?.rank ?? 0 };
  const last = queue.images[rank].findings.length - 1;
  const finding = place?.filename === filename ? Math.min(place.finding, last) : 0;
  return { filename, finding, rank };
}

/**
 * One finding on or back, across images, or `null` where there is nothing
 * further. From an image outside the queue, on is the image now at its rank and
 * back the one before.
 */
function step(queue: FindingsQueue, place: QueuePlace, delta: 1 | -1): QueuePlace | null {
  const current = queue.images.findIndex(image => image.filename === place.filename);
  let rank: number;
  if (current >= 0) {
    const finding = place.finding + delta;
    if (finding >= 0 && finding < queue.images[current].findings.length) {
      return { ...place, finding };
    }
    rank = current + delta;
  } else {
    rank = delta > 0 ? place.rank : place.rank - 1;
  }
  const image = queue.images[rank];
  if (!image) return null;
  return {
    filename: image.filename,
    finding: delta > 0 ? 0 : image.findings.length - 1,
    rank,
  };
}

function findingAt(queue: FindingsQueue, place: QueuePlace): QueuedFinding | null {
  const image = queue.images.find(queued => queued.filename === place.filename);
  return image?.findings[place.finding] ?? null;
}

/** `position` counts from 1 among all of the queue's findings, 0 with none current. */
function queuePosition(
  queue: FindingsQueue,
  place: QueuePlace | null
): { position: number; total: number } {
  let before = 0;
  let total = 0;
  queue.images.forEach((image, rank) => {
    if (place && rank < place.rank) before += image.findings.length;
    total += image.findings.length;
  });
  const found = place !== null && findingAt(queue, place) !== null;
  return { position: found ? before + place.finding + 1 : 0, total };
}

/**
 * Whether two findings name the same place. Boxes and positions are compared by
 * identity, so both queues must be made from the same files.
 */
export function sameFinding(a: QueuedFinding | null, b: QueuedFinding | null): boolean {
  if (a === null || b === null) return a === b;
  if (a.filename !== b.filename || a.kind !== b.kind) return false;
  if (a.model === 'detector' && b.model === 'detector') {
    return a.match.detection === b.match.detection && a.match.label?.id === b.match.label?.id && a.part === b.part;
  }
  return (
    a.model === 'classifier' &&
    b.model === 'classifier' &&
    a.track === b.track &&
    a.positions[0] === b.positions[0]
  );
}

/**
 * The place in `now` of the first finding after `place` in `before` that is
 * still in `now`, or `null` where none is.
 */
function nextStillQueued(
  before: FindingsQueue,
  place: QueuePlace,
  now: FindingsQueue
): QueuePlace | null {
  const later = before.images
    .slice(place.rank)
    .flatMap((image, i) => (i === 0 ? image.findings.slice(place.finding + 1) : image.findings));
  for (const wanted of later) {
    for (const [rank, image] of now.images.entries()) {
      const finding = image.findings.findIndex(found => sameFinding(found, wanted));
      if (finding >= 0) return { filename: image.filename, finding, rank };
    }
  }
  return null;
}

const NO_FILES: FindingsFiles = { predictions: null, scoredPositions: null };

/** Called after every change. `selected` is whether it selected another image. */
export type StepperListener = (selected: boolean) => void;

/**
 * Steps through the queue of one session's archive. While something listens to
 * it, it listens to the session and settles after each change, outside a drag
 * (`docs/UI.md` § The editor steps through a findings file).
 */
export class FindingsStepper {
  private readonly _session: EditSession;
  private _files: FindingsFiles = NO_FILES;
  private _row: RowFilter | null = null;
  private _struck: ReadonlySet<string> = new Set();
  private _queue: FindingsQueue | null = null;
  private _place: QueuePlace | null = null;
  /** For {@link reason}. */
  private _justChecked: Promise<{ filename: string; point: Point } | null> = Promise.resolve(null);
  private readonly _listeners = new Set<StepperListener>();
  private _unsubscribe: (() => void) | null = null;

  constructor(session: EditSession) {
    this._session = session;
  }

  /**
   * Calls `listener` after every change, and the first listener also at once.
   * Returns a function that stops it.
   */
  subscribe(listener: StepperListener): () => void {
    this._listeners.add(listener);
    if (this._unsubscribe === null) {
      this._unsubscribe = this._session.subscribe(() => {
        this._settle();
        this._tell(false);
      });
      this._settle();
      this._tell(false);
    }
    return () => {
      this._listeners.delete(listener);
      if (this._listeners.size > 0) return;
      this._unsubscribe?.();
      this._unsubscribe = null;
    };
  }

  /** `null` while no file is open. */
  get queue(): FindingsQueue | null {
    return this._queue;
  }

  /** `null` with none, as on an image outside the queue. */
  get finding(): QueuedFinding | null {
    return (this._queue && this._place && findingAt(this._queue, this._place)) ?? null;
  }

  /** `position` counts from 1, 0 with no current finding. */
  get position(): { position: number; total: number } {
    return this._queue ? queuePosition(this._queue, this._place) : { position: 0, total: 0 };
  }

  canStep(delta: 1 | -1): boolean {
    return this._queue !== null && this._place !== null && step(this._queue, this._place, delta) !== null;
  }

  /**
   * Takes the open files and the picked row of the statistics table, and goes
   * to the queue's first finding, selecting its image. With `refused`, as when
   * a refusal is shown with the files, the place stays. A new scored-positions
   * file starts with no finding struck.
   */
  setFiles(files: FindingsFiles, row: RowFilter | null, refused = false) {
    const before = this._files;
    this._files = files;
    this._row = row;
    this._queue = null;
    if (before.scoredPositions !== files.scoredPositions) this._struck = new Set();
    if (!refused && (files.predictions || files.scoredPositions)) {
      this._place = null;
      const first = findingsQueue(
        this._session.archive.getManifest(),
        this._session.archive.getImages(),
        files,
        this._struck,
        row
      ).images[0];
      if (first) this._goTo({ filename: first.filename, finding: 0, rank: 0 });
    }
    this._settle();
    this._tell(false);
  }

  /** Goes one finding on or back, across images. */
  step(delta: 1 | -1) {
    if (!this._queue || !this._place) return;
    const next = step(this._queue, this._place, delta);
    if (next) this._goTo(next);
  }

  /**
   * The label is right: adds a checked point that covers the current finding,
   * as one history entry, and goes to the first finding after it still in the
   * queue.
   */
  async check() {
    const queue = this._queue;
    const place = this._place;
    const finding = queue && place && findingAt(queue, place);
    if (!finding) return;
    const filename = this._session.image!.filename;
    const added = this._session.addCheckedPoint(findingCentre(finding));
    this._justChecked = added.then(point => point && { filename, point });
    await added;
    this._settle();
    const next = nextStillQueued(queue!, place!, this._queue!);
    if (next) this._goTo(next);
  }

  /**
   * Sets `reason` on the point the last check set, on its image, once that
   * check has written it.
   */
  async reason(reason: string) {
    const checked = await this._justChecked;
    if (!checked) return;
    await this._session.setCheckedReason(checked.filename, checked.point, reason);
  }

  private _settle() {
    if (this._session.dragging) return;
    if (!this._files.predictions && !this._files.scoredPositions) {
      this._queue = null;
      this._place = null;
      return;
    }
    const manifest = this._session.archive.getManifest();
    const images = this._session.archive.getImages();
    if (this._queue) this._struck = strike(this._queue, manifest, images, this._struck);
    this._queue = findingsQueue(manifest, images, this._files, this._struck, this._row);
    this._place = settle(this._queue, this._session.image?.filename ?? null, this._place);
  }

  private _goTo(place: QueuePlace) {
    const selected = this._session.image?.filename !== place.filename;
    if (selected) this._session.selectImage(place.filename);
    this._place = place;
    this._tell(selected);
  }

  private _tell(selected: boolean) {
    for (const listener of this._listeners) listener(selected);
  }
}
