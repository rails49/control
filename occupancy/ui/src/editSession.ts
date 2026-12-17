import { blockLength, distanceAlong, getDPT, make_id, nearestOnTrack as placeOnTrack } from '@rails49/r49';
import type {
  Block,
  ReferencePoint,
  CarLabel,
  CheckedPoint,
  ExclusionZone,
  Image,
  Layout,
  ManifestData,
  Click,
  Point,
  R49Archive,
  Sensor,
  WorldPoint,
} from '@rails49/r49';
import {
  carCovering,
  carUnderPointer,
  dptAtHeight,
  dragHandles,
  dragTo,
  gaugeMm,
  hitTest,
  samePoint,
  trackWidthPx,
} from './geometry.js';
import type { DragHandle, HitKind, HitScene, HitTarget, Size } from './geometry.js';
import { EditHistory, revealTarget, revealView } from './history.js';
import type { HistoryEntry, HistoryGesture, HistoryHighlight, HistoryTarget } from './history.js';
import { TOOLS, toolsFor } from './tools.js';
import { grab, grabRadius, pixel, NONE, NO_TRACK_NOTICE } from './chain.js';
import type { Chain, ChainContext, ChainTool, ChainView, ClickResult } from './chain.js';
import { carTool, edited } from './carChain.js';
import {
  TrackChain,
  clickHitAt,
  insertAt,
  lineOf,
  markedClick,
  recordLine,
  refitLine,
  trackHitAt,
  trackHover,
  trackTool,
  tracks,
  withClickAt,
  withClickIn,
  withoutClick,
  writeTrack,
} from './trackChain.js';
import type { TrackHover, TrackPreview } from './trackChain.js';
import { fitOptions } from './trackFit.js';
import type { Refusal } from './trackFit.js';
import { nearestGap, nearestOnTrack, SNAP_TRACK_WIDTHS, wayAlong } from './track.js';
import type { ClickHit, Track, TrackHit } from './track.js';
import type { EditorTool, EditView, ToolSpec } from './tools.js';
import { refusalText } from './trackHint.js';
import { sensorId, sensorIdRefusal } from './sensorId.js';
import type { SensorFields } from './sensorId.js';
import { ZoneChain, withPointAt, writeZone, zoneAt, zonePointAt, zoneTool, zones } from './zoneChain.js';
import type { ZonePointHit } from './zoneChain.js';
import { BLOCK_REFUSALS, blockLeftNotice, blockName, blockNameRefusal, blockSensorIds, blockViews, pairName } from './block.js';
import type { BlockEnd, BlockView } from './block.js';

export type { ChainView, ClickResult } from './chain.js';
export type { SensorFields } from './sensorId.js';

/**
 * `make_id` nodes. Each kind of id has its own: `imageAdd.ts` has 3 for
 * captured images and `carChain.ts` 5 for cars.
 */
const IMAGE_NODE_ID = 2;
const SENSOR_NODE_ID = 4;

/** The folder every image but the reference image is stored in. */
const IMAGES_FOLDER = 'images/';

export const REFERENCE_DELETE_MESSAGE = 'The reference image cannot be deleted. The layout is drawn on it.';

/**
 * `img_<id>` with `name`'s extension, which says how the bytes decode, or
 * `.jpg` where it has none.
 */
function generatedFilename(name: string): string {
  const dot = name.lastIndexOf('.');
  const extension = dot > 0 ? name.slice(dot) : '.jpg';
  return `img_${make_id(IMAGE_NODE_ID)}${extension}`;
}

export const NEW_ARCHIVE_MESSAGE =
  'The layout changed, so images from now on go to a new archive. The images already on the box stay with this one.';

/**
 * What a save sends, to compare: the manifest's id, and the layout that id
 * names (the calibration, the tracks, the scale, the resolution and the
 * reference image) as one string.
 */
export interface SavedLayout {
  readonly id: string;
  readonly layout: string;
}

function savedLayout(manifest: ManifestData): SavedLayout {
  const { layout, camera, reference } = manifest;
  return {
    id: manifest.id,
    layout: JSON.stringify([layout.calibration, layout.tracks ?? [], layout.scale, camera.resolution, reference]),
  };
}

export interface AddedImage {
  /** The name it asks to be stored under, without the folder. */
  readonly filename: string;
  readonly bytes: Uint8Array;
  /** Undefined when the bytes did not decode. */
  readonly size?: Size;
}

/**
 * What a context menu acts on. A subject with no id carries a pixel, so an
 * operation on it can check it is still there.
 */
export type MenuSubject =
  | { readonly kind: 'car'; readonly id: string }
  | { readonly kind: 'sensor'; readonly id: string }
  | { readonly kind: 'calibration'; readonly index: number; readonly px: Point }
  /**
   * A whole track; `px` is where its first node was. On a line with clicks,
   * `gap` is the gap under the pointer and whether it was straight.
   */
  | {
      readonly kind: 'track';
      readonly line: number;
      readonly px: Point;
      readonly gap?: { readonly index: number; readonly straight: boolean };
    }
  /** Click `index` of a track; `px` is where it was. */
  | { readonly kind: 'track-click'; readonly line: number; readonly index: number; readonly px: Point }
  /** A checked point of the image on screen, at `px`. */
  | { readonly kind: 'checked'; readonly px: Point }
  /** Exclusion zone `index`; `px` is where its first point was. */
  | { readonly kind: 'zone'; readonly index: number; readonly px: Point };

/** Car ends are left out, so a right-click on a coupling falls through to the car's body. */
const MENU_HIT_KINDS: readonly HitKind[] = ['sensor', 'calibration'];

/** A drag in progress. One entry is written at `end`, or none. */
export interface Drag {
  /** Moves what was grabbed by the pointer's travel from where the drag began. */
  move(to: Point): void;
  end(): Promise<void>;
  /** Puts back what moved. */
  cancel(): Promise<void>;
}

/** What an undo or redo changed, for the editor to highlight. */
export interface Reveal {
  readonly highlights: readonly HistoryHighlight[];
}

/** The layout fields the settings dialog edits, apart from the camera height. */
export type LayoutSettings = Partial<Pick<Layout, 'name' | 'scale' | 'description' | 'contact'>>;

export interface RulerView {
  /** In image pixels, in the order they were placed. */
  readonly marks: readonly Point[];
  /**
   * One per pair of neighbouring marks, as the points it is drawn through:
   * along the track when both are on the same one, else the two marks.
   */
  readonly legs: readonly (readonly Point[])[];
  readonly heightMm: number;
  readonly heightRefusal: string | null;
  /**
   * The legs' length in whole mm at that height, or null below two marks or
   * where DPT does not resolve at that height.
   */
  readonly totalMm: number | null;
}

/** `on` is the track the mark landed on and its place along it, or null off every track. */
interface Mark {
  readonly at: Point;
  readonly on: { readonly track: Track; readonly along: number } | null;
}

/** `reveal` is what an undo or redo changed, or null after any other change. */
export type SessionListener = (reveal: Reveal | null) => void;

/**
 * The editing rules for one archive (`docs/UI.md` § State: props down, events
 * up). Every write goes through `history`. Points are in image pixels, and
 * `scale` is image pixels per screen pixel.
 */
export class EditSession {
  readonly archive: R49Archive;
  readonly history = new EditHistory();

  private _filename: string | null;
  /** Where the current image was last seen, for picking a neighbour once it is gone. */
  private _index = 0;
  private _view: EditView = 'setup';
  private _tool: EditorTool = 'calibration';
  private _chain: Chain | null = null;
  private _drag: Drag | null = null;
  private _refusal: Refusal | null = null;
  /**
   * Where the last click edited or said what to do under the track tool with no
   * chain live, and the tracks it left; null after any other click. It tells
   * the second click of a double-click.
   */
  private _trackEdit: { at: Point; tracks: readonly Track[] } | null = null;
  private _held: number | null = null;
  private _marks: Mark[] = [];
  /** In mm: the reference height until one is typed. */
  private _rulerHeight: number;
  private _blockStart: BlockEnd | null = null;
  private readonly _listeners = new Set<SessionListener>();
  private readonly _noticeListeners = new Set<(message: string) => void>();
  private readonly _context: ChainContext = {
    manifest: () => this.archive.getManifest(),
    images: () => this.archive.getImages(),
    image: () => this.image,
    scene: () => this._scene(),
    snap: at => this._snap(at),
    record: (label, target, mutate) => this._record(label, target, mutate),
    refuse: reason => this._refuse(reason),
    notify: message => this._notify(message),
    changed: () => this._changed(),
    writeLayout: changes => this._writeLayout(changes),
    writeImage: (filename, changes) => this._writeImage(filename, changes),
  };

  /** What the service holds, or null before the archive is on it. */
  private _saved: SavedLayout | null;
  private _newArchive = false;
  private readonly _corpus: boolean;

  /**
   * `saved` is false for a fresh archive, which the first save creates on the
   * service. `newArchive` is true for one a new reference image just started.
   * `corpus` is true for a corpus archive: it keeps its id when its layout
   * changes, and it has no sensors file.
   */
  constructor(
    archive: R49Archive,
    {
      saved = true,
      newArchive = false,
      corpus = false,
    }: { saved?: boolean; newArchive?: boolean; corpus?: boolean } = {}
  ) {
    this.archive = archive;
    this.history.attach(archive);
    this._filename = archive.getImages()[0]?.filename ?? null;
    this._rulerHeight = archive.getManifest().layout.calibration.reference_height_mm ?? 0;
    this._saved = saved ? savedLayout(archive.getManifest()) : null;
    this._newArchive = newArchive;
    this._corpus = corpus;
  }

  /**
   * Readies the manifest for a save, and returns what goes. An archive id names
   * one layout, so where the layout changed since the last save and the id did
   * not, the manifest gets a new id. That is not an edit, and undo does not
   * take it back.
   */
  prepareSave(): SavedLayout {
    const manifest = this.archive.getManifest();
    const now = savedLayout(manifest);
    if (!this._corpus && this._saved && now.id === this._saved.id && now.layout !== this._saved.layout) {
      manifest.id = make_id();
      return { ...now, id: manifest.id };
    }
    return now;
  }

  /** Marks `sent`, from {@link prepareSave}, as what the service holds. */
  layoutSaved(sent: SavedLayout) {
    const minted = this._saved !== null && sent.id !== this._saved.id;
    this._saved = sent;
    if (!minted) return;
    this._newArchive = true;
    this._changed();
  }

  /** Whether the archive got a new id, so images from now on go to a new archive. */
  get newArchive(): boolean {
    return this._newArchive;
  }

  /** Calls `listener` after every change. Returns a function that stops it. */
  subscribe(listener: SessionListener): () => void {
    this._listeners.add(listener);
    return () => this._listeners.delete(listener);
  }

  /** Calls `listener` with each toast the session asks for. Returns a function that stops it. */
  subscribeNotices(listener: (message: string) => void): () => void {
    this._noticeListeners.add(listener);
    return () => this._noticeListeners.delete(listener);
  }

  /** In Setup the reference image. Undefined when the archive has none. */
  get image(): Image | undefined {
    const images = this.archive.getImages();
    if (this._view === 'setup') {
      return images.find(image => image.filename === this.archive.getManifest().reference);
    }
    return (
      images.find(image => image.filename === this._filename) ??
      images[Math.min(this._index, images.length - 1)]
    );
  }

  /** 0 when there is none. */
  get imageIndex(): number {
    const image = this.image;
    return image ? this.archive.getImages().indexOf(image) : 0;
  }

  get tool(): EditorTool {
    return this._tool;
  }

  get view(): EditView {
    return this._view;
  }

  /**
   * The tools the view offers. A corpus archive has no sensors file, so it gets
   * no sensor tool and no block tool.
   */
  get tools(): readonly ToolSpec[] {
    const tools = toolsFor(this._view);
    return this._corpus ? tools.filter(spec => spec.tool !== 'sensor' && spec.tool !== 'block') : tools;
  }

  /**
   * Starts `view` on its first tool, and ends a live chain and the ruler's
   * marks. Leaving Setup shows again the image shown before.
   */
  setView(view: EditView) {
    if (view === this._view) return;
    this._enterView(view);
    this._changed();
  }

  /** {@link setView} without telling the listeners. */
  private _enterView(view: EditView) {
    this._view = view;
    this._tool = this.tools[0].tool;
    this._endChainAndMarks();
    this._refusal = null;
  }

  /** Whether DPT resolves. */
  get calibrated(): boolean {
    return getDPT(this.archive.getManifest()) !== null;
  }

  /**
   * The ruler's marks, legs and total (`SPEC.md` § The ruler). Each read
   * measures every leg again.
   */
  get ruler(): RulerView {
    const manifest = this.archive.getManifest();
    const dpt = getDPT(manifest);
    const closedPx = dpt === null ? 0 : SNAP_TRACK_WIDTHS * trackWidthPx(dpt);
    const marks = this._marks.map(mark => mark.at);
    const measured = this._marks.slice(1).map((b, i) => {
      const a = this._marks[i];
      if (dpt !== null && a.on && b.on && a.on.track === b.on.track) {
        const { track } = a.on;
        return {
          points: wayAlong(track.nodes, a.on.along, b.on.along, closedPx),
          px: distanceAlong(track, a.on.along, b.on.along, dpt),
        };
      }
      return { points: [a.at, b.at], px: Math.hypot(b.at.x - a.at.x, b.at.y - a.at.y) };
    });
    const legs = measured.map(leg => leg.points);
    const px = measured.reduce((sum, leg) => sum + leg.px, 0);
    const { calibration, scale } = manifest.layout;
    const h = calibration.camera_height_mm;
    const heightRefusal =
      h !== undefined && this._rulerHeight >= h ? `Must be below the camera height of ${h} mm.` : null;
    const dptAt = dpt === null ? null : dptAtHeight(dpt, calibration, this._rulerHeight);
    const totalMm =
      legs.length === 0 || dptAt === null ? null : Math.round((px / dptAt) * gaugeMm(scale));
    return { marks, legs, heightMm: this._rulerHeight, heightRefusal, totalMm };
  }

  /** Unlike {@link ruler}, it measures nothing. */
  get markCount(): number {
    return this._marks.length;
  }

  get chain(): ChainView | null {
    return this._chain?.view() ?? null;
  }

  /** The layout's tracks, the one a track chain is laying included. */
  get tracks(): readonly Track[] {
    return tracks(this._context);
  }

  /**
   * Why the last click or edit under the track tool was refused, or null once
   * the next begins or the line ends.
   */
  get refusal(): Refusal | null {
    return this._refusal;
  }

  /**
   * The next gap a click at `at` would add to a live track chain, or null where
   * it would add nothing. Writes nothing.
   */
  previewTrack(at: Point, scale: number): TrackPreview | null {
    return this._chain instanceof TrackChain ? this._chain.preview(at, scale) : null;
  }

  /** What a click at `at` would act on under the track tool with no chain live, or null. */
  hoverTrack(at: Point, scale: number): TrackHover | null {
    if (this._chain || this._tool !== 'track' || this._gated('track')) return null;
    return trackHover(this._context, at, scale);
  }

  /** The layout's exclusion zones, the one a zone chain is drawing included. */
  get zones(): readonly ExclusionZone[] {
    return zones(this._context);
  }

  get dragging(): boolean {
    return this._drag !== null;
  }

  /**
   * The line a drag of one of its clicks, or an insert into it, is changing
   * with no chain live, or null.
   */
  get heldLine(): number | null {
    return this._held;
  }

  /**
   * Where a click at `at` would put the next end of a live car chain, or null
   * with no track near.
   */
  previewCar(at: Point): Point | null {
    return this._snap(at);
  }

  /** The car on the image on screen, or undefined once it is gone. */
  car(id: string): CarLabel | undefined {
    return this.image?.labels.find(car => car.id === id);
  }

  sensor(id: string): Sensor | undefined {
    return this._sensors().find(sensor => sensor.id === id);
  }

  /**
   * Makes `tool` the active one, if the view offers it, and ends a live chain
   * and the ruler's marks. A gated tool drops back to the view's first tool.
   */
  selectTool(tool: EditorTool) {
    if (tool === this._tool || !this.tools.some(spec => spec.tool === tool)) return;
    this._tool = tool;
    this._endChainAndMarks();
    this._refusal = null;
    this._changed();
  }

  removeLastMark() {
    if (this._tool !== 'ruler' || this._marks.length === 0) return;
    this._marks = this._marks.slice(0, -1);
    this._changed();
  }

  clearMarks() {
    if (this._tool !== 'ruler' || this._marks.length === 0) return;
    this._marks = [];
    this._changed();
  }

  /** The height stays until the archive closes. */
  setRulerHeight(mm: number) {
    this._rulerHeight = mm;
    this._changed();
  }

  /**
   * Does nothing in Setup, which shows only the reference image. Another image
   * ends a car chain.
   */
  selectImage(filename: string) {
    if (this._select(filename)) this._changed();
  }

  private _select(filename: string): boolean {
    if (this._view === 'setup' || filename === this.image?.filename) return false;
    if (!this.archive.getImages().some(image => image.filename === filename)) return false;
    this._filename = filename;
    return true;
  }

  /** Ends a live chain and drops the block tool's first end. What the chain wrote stays. */
  endChain() {
    if (!this._chain && !this._blockStart) return;
    this._chain = null;
    this._blockStart = null;
    this._refusal = null;
    this._changed();
  }

  /**
   * A click at `at`. With `alt`, a ruler mark lands where it is clicked. A live
   * chain, the ruler and the block tool take the click first, then the car,
   * track or zone tool, then an object under the pointer whatever the tool,
   * then the tool.
   */
  async click(at: Point, scale: number, alt = false): Promise<ClickResult> {
    const px = pixel(at);
    this._attempt();

    const last = this._trackEdit;
    this._trackEdit = null;
    if (this._chain) return this._chain.extend(at, scale);
    if (this._tool === 'ruler') {
      const dpt = getDPT(this.archive.getManifest());
      if (dpt === null) return NONE;
      this._marks = [...this._marks, alt ? { at: { x: at.x, y: at.y }, on: null } : this._mark(at, scale, dpt)];
      this._changed();
      return NONE;
    }
    if (this._tool === 'block') return this._blockClick(at, scale);

    const chainTool = CHAIN_TOOLS[this._tool];
    const chainHit = chainTool && !this._gated(this._tool) ? chainTool(this._context, at, scale) : null;
    if (chainHit?.kind === 'chain') {
      this._chain = chainHit.chain;
      this._changed();
      return NONE;
    }
    if (chainHit && this._tool === 'track') {
      // The second click of a double-click: it does nothing and says nothing.
      if (last && last.tracks === tracks(this._context) && Math.hypot(at.x - last.at.x, at.y - last.at.y) <= grabRadius(scale)) return NONE;
      const result = await chainHit.run();
      this._trackEdit = { at, tracks: tracks(this._context) };
      return result;
    }
    if (chainHit) return chainHit.run();

    const hit = hitTest(this._scene(), at, grab(scale));
    if (hit) return this._clickOn(hit);

    switch (this._tool) {
      case 'calibration':
        return { kind: 'place-reference-point', px };
      case 'sensor':
        if (this._gated('sensor')) return NONE;
        return this._placeSensor(px);
      case 'car':
      case 'track':
      case 'zone':
        return NONE;
    }
  }

  /** The first click holds end `A` and writes nothing. The second asks for the block's name. */
  private async _blockClick(at: Point, scale: number): Promise<ClickResult> {
    const manifest = this.archive.getManifest();
    if (getDPT(manifest) === null) {
      this._blockStart = null;
      this._changed();
      return { kind: 'notice', message: BLOCK_REFUSALS['not-calibrated'] };
    }
    const end = this._blockEnd(at, scale);
    if (!end) return NO_TRACK_NOTICE;
    const start = this._blockStart;
    if (!start) {
      this._blockStart = end;
      this._changed();
      return NONE;
    }
    if (Math.hypot(end.at.x - start.at.x, end.at.y - start.at.y) <= grabRadius(scale)) return NONE;
    this._blockStart = null;
    this._changed();
    const length = blockLength(manifest, start.at, end.at);
    if (typeof length === 'string') return { kind: 'notice', message: BLOCK_REFUSALS[length] };
    return { kind: 'name-block', ends: [start, end], name: pairName(start.sensor, end.sensor) };
  }

  /** Each block as Setup draws it. Each read measures every block again. */
  get blocks(): readonly BlockView[] {
    return blockViews(this.archive.getManifest(), this._sensors(), this.archive.getBlocks());
  }

  /** The block tool's first end, until its second click, or null. */
  get blockStart(): Point | null {
    return this._blockStart?.at ?? null;
  }

  /** The sensor under the pointer, else the nearest track, else null. */
  private _blockEnd(at: Point, scale: number): BlockEnd | null {
    const hit = hitTest(this._scene(), at, grab(scale), ['sensor']);
    const sensor = hit?.kind === 'sensor' ? this.sensor(hit.id) : undefined;
    if (sensor) return { at: { x: sensor.x, y: sensor.y }, sensor: sensor.id };
    const on = this._snap(at);
    return on && { at: on, sensor: null };
  }

  /**
   * Makes the block the block tool asked the name of, as one entry. An end that
   * is a sensor is renamed, and any other end gets a new one. Writes nothing
   * where an end's sensor is gone, the ends are not on one track any more, or
   * the name is refused.
   */
  async makeBlock(ends: readonly [BlockEnd, BlockEnd], name: string) {
    if (ends.some(end => end.sensor !== null && !this.sensor(end.sensor))) return;
    if (typeof blockLength(this.archive.getManifest(), ends[0].at, ends[1].at) === 'string') return;
    await this._nameBlock('make block', ends, name);
  }

  /**
   * Renames block `name` and both its sensors to `to`, as one entry. Writes
   * nothing where the block is gone or the name is refused.
   */
  async renameBlock(name: string, to: string) {
    if (!this.archive.getBlocks().some(block => block.name === name)) return;
    const ends = blockSensorIds(name).map(id => {
      const sensor = this.sensor(id)!;
      return { at: { x: sensor.x, y: sensor.y }, sensor: id };
    });
    await this._nameBlock('rename block', [ends[0], ends[1]], to, name);
  }

  /** Takes block `name` off the list, as one entry. Its sensors stay. */
  async removeBlock(name: string) {
    const blocks = this.archive.getBlocks();
    if (!blocks.some(block => block.name === name)) return;
    await this._record('remove block', { kind: 'layout' }, () => {
      this._writeLayout({ blocks: blocks.filter(block => block.name !== name) });
    });
  }

  /** The name of the block sensor `id` is an end of, or null. */
  blockOf(id: string): string | null {
    return this.archive.getBlocks().find(block => blockSensorIds(block.name).includes(id))?.name ?? null;
  }

  /**
   * Writes `ends` as the sensors of block `text`, unless the name is refused.
   * `from` is the block renamed, which leaves the list with no notice.
   */
  private async _nameBlock(label: string, ends: readonly [BlockEnd, BlockEnd], text: string, from?: string) {
    const own = ends.map(end => end.sensor);
    const taken = this._sensors().map(sensor => sensor.id).filter(id => !own.includes(id));
    if (blockNameRefusal(text, taken) !== null) return;
    const name = blockName(text);
    const ids = blockSensorIds(name);
    const renamed = this._sensors().map(sensor => {
      const end = own.indexOf(sensor.id);
      return end < 0 ? sensor : { ...sensor, id: ids[end] };
    });
    const made = ends.flatMap((end, i) => (end.sensor === null ? [{ id: ids[i], x: end.at.x, y: end.at.y }] : []));
    const blocks = [...this.archive.getBlocks().filter(block => block.name !== name && block.name !== from), { name }];
    await this._record(label, { kind: 'layout' }, () => {
      this._writeLayout({ sensors: [...renamed, ...made], blocks });
    });
  }

  /**
   * Comes after the two clicks the browser sends before a double-click. On the
   * click a live track chain goes on from, it asks for the next gap to be
   * straight.
   */
  doubleClick(at: Point, scale: number) {
    if (!(this._chain instanceof TrackChain)) return;
    this._chain.straighten(at, scale);
    this._changed();
  }

  private _clickOn(hit: HitTarget): ClickResult {
    switch (hit.kind) {
      case 'calibration': {
        const point = this._points()[hit.index];
        if (!point) return NONE;
        return { kind: 'edit-reference-point', index: hit.index, px: point.px, world: point.world };
      }
      case 'sensor': {
        const sensor = this.sensor(hit.id);
        if (!sensor) return NONE;
        return { kind: 'edit-sensor', id: sensor.id, name: sensor.name ?? null };
      }
      case 'car-endpoint':
      case 'coupler':
        return NONE;
    }
  }

  /**
   * Starts a drag of what is under `at`, or returns null. A second drag while
   * one is open is refused. While a track chain is live only a click of its
   * line is grabbed, and while a zone chain is live nothing is. A car chain
   * goes on, unless it is still at its start.
   */
  beginDrag(at: Point, scale: number): Drag | null {
    if (this._drag) return null;
    if (this._chain instanceof TrackChain) return this._grabTraced(this._chain, at, scale);
    if (this._chain instanceof ZoneChain) return null;
    const drag = this._grab(at, scale);
    if (drag && this._chain?.atStart()) this._chain = null;
    return drag;
  }

  private _grab(at: Point, scale: number): Drag | null {
    const point = this._zonePointHit(at, scale);
    if (point) return this._grabZonePoint(point, at);
    const click = this._clickHit(at, scale);
    if (click) return this._grabClick(click, at);
    const scene = this._scene();
    const hit = hitTest(scene, at, grab(scale));
    if (!hit) return this._grabInsert(at);
    const handles = dragHandles(hit, scene);
    if (handles.length === 0) return null;
    const filename = this.image?.filename;
    const labels = scene.cars;

    const gesture = this._beginGesture(hit, filename);
    const drag: Drag = {
      move: to => {
        if (this._drag !== drag) return;
        this._moveHandles(handles, filename, { x: to.x - at.x, y: to.y - at.y });
        this._changed();
      },
      end: async () => {
        if (this._drag !== drag) return;
        this._drag = null;
        if (filename) this._uncheck(filename, labels);
        await gesture.commit();
        this._changed();
      },
      cancel: async () => {
        if (this._drag !== drag) return;
        this._moveHandles(handles, filename, { x: 0, y: 0 }, false);
        await drag.end();
      },
    };
    this._drag = drag;
    return drag;
  }

  private _grabClick(hit: ClickHit, at: Point): Drag {
    const clicks = tracks(this._context)[hit.line].clicks!;
    return this._dragLine(hit.line, 'move click', clicks[hit.index], at, to => withClickAt(clicks, hit.index, to));
  }

  private _grabZonePoint(hit: ZonePointHit, at: Point): Drag {
    const points = zones(this._context)[hit.zone].points;
    const gesture = this.history.beginGesture('move zone point', { kind: 'layout' });
    return this._dragClick(
      points[hit.index],
      at,
      to => {
        writeZone(this._context, hit.zone, withPointAt(points, hit.index, to));
        return null;
      },
      async to => {
        writeZone(this._context, hit.zone, to ? withPointAt(points, hit.index, to) : points);
        await gesture.commit();
      }
    );
  }

  /**
   * Under the track tool, a press near a line inserts a click into the nearest
   * gap and drags it. Null when no line with clicks is near.
   */
  private _grabInsert(at: Point): Drag | null {
    if (this._tool !== 'track' || this._gated('track')) return null;
    const insert = insertAt(this._context, at);
    if (!insert || insert.gap === null) return null;
    const { line, gap } = insert;
    const clicks = tracks(this._context)[line].clicks!;
    return this._dragLine(line, 'insert click', pixel(at), at, to => withClickIn(clicks, gap, to));
  }

  /**
   * Drags a click of line `line`, which starts at `from` and is grabbed at
   * `at`, as one entry `label`. `clicksAt(to)` gives the line's clicks with it
   * at `to`. Each move builds the line again, and where the rule refuses, the
   * last line it built stays. A release at such a place, or back at `from`,
   * leaves the line as it was.
   */
  private _dragLine(line: number, label: string, from: Point, at: Point, clicksAt: (to: Point) => Click[]): Drag {
    const start = tracks(this._context)[line];
    const opts = fitOptions(this._scene().dpt!);
    const gesture = this.history.beginGesture(label, { kind: 'layout' });
    let shown = start;
    this._held = line;
    return this._dragClick(
      from,
      at,
      to => {
        const clicks = clicksAt(to);
        const built = lineOf(clicks, opts);
        if (built.kind === 'line') shown = built.track;
        writeTrack(this._context, line, { ...shown, clicks });
        return built.kind === 'line' ? null : built.reason;
      },
      async to => {
        this._held = null;
        writeTrack(this._context, line, (to && refitLine(this._context, clicksAt(to))) || start);
        await gesture.commit();
      }
    );
  }

  /**
   * Drags a click of the line a live track chain traces, and nothing else. On
   * release the chain writes the move.
   */
  private _grabTraced(chain: TrackChain, at: Point, scale: number): Drag | null {
    const click = this._tracedClick(chain, at, scale);
    if (!click) return null;
    return this._dragClick(
      this._clickAt(click),
      at,
      to => chain.hold(click.index, to),
      async to => {
        chain.hold(click.index, null);
        if (to) await chain.move(click.index, to);
      }
    );
  }

  /**
   * Drags a click from `from`, grabbed at `at`. `show` draws it at each place
   * and returns why the rule refuses it there, which the hint says. `drop`
   * takes where it was let go, or null when it is back at `from` or the drag
   * was cancelled.
   */
  private _dragClick(
    from: Point,
    at: Point,
    show: (to: Point) => Refusal | null,
    drop: (to: Point | null) => Promise<void>
  ): Drag {
    let to = from;
    const drag: Drag = {
      move: p => {
        if (this._drag !== drag) return;
        to = dragTo({ from }, { x: p.x - at.x, y: p.y - at.y });
        this._refusal = show(to);
        this._changed();
      },
      end: async () => {
        if (this._drag !== drag) return;
        this._drag = null;
        this._attempt();
        await drop(samePoint(to, from) ? null : to);
        this._changed();
      },
      cancel: async () => {
        if (this._drag !== drag) return;
        to = from;
        await drag.end();
      },
    };
    this._drag = drag;
    return drag;
  }

  private _clickAt(click: ClickHit): Point {
    return tracks(this._context)[click.line].clicks![click.index];
  }

  private _clickSubject(click: ClickHit): MenuSubject & { kind: 'track-click' } {
    return { kind: 'track-click', line: click.line, index: click.index, px: this._clickAt(click) };
  }

  private _tracedClick(chain: TrackChain, at: Point, scale: number): ClickHit | null {
    const click = this._clickHit(at, scale);
    return click && click.line === chain.line ? click : null;
  }

  /**
   * What a menu would act on, or null. A live chain or the block tool's first
   * end is ended instead, except on a click of the traced line other than the
   * last: that click is returned and the chain goes on. With
   * `checkedPointsDrawn`, a checked point comes before any other object.
   */
  rightClick(at: Point, scale: number, checkedPointsDrawn = false): MenuSubject | null {
    if (this._chain) {
      const traced = this._chain instanceof TrackChain ? this._tracedClick(this._chain, at, scale) : null;
      const subject = traced && this._clickSubject(traced);
      if (subject && !samePoint(subject.px, this._chain.view().end)) return subject;
      this.endChain();
      return null;
    }
    if (this._blockStart) {
      this.endChain();
      return null;
    }
    const point = checkedPointsDrawn
      ? this.image?.checked?.find(p => Math.hypot(p.x - at.x, p.y - at.y) <= grabRadius(scale))
      : undefined;
    if (point) return { kind: 'checked', px: point };
    const click = this._clickHit(at, scale);
    if (click) return this._clickSubject(click);
    const trackHit = this._trackHit(at, scale);
    if (trackHit) {
      const line = tracks(this._context)[trackHit.line];
      const px = pointOf(line.nodes[0]);
      if (!line.clicks || line.clicks.length < 2) return { kind: 'track', line: trackHit.line, px };
      const index = nearestGap(line, at);
      return { kind: 'track', line: trackHit.line, px, gap: { index, straight: line.clicks[index].straight === true } };
    }
    const zone = this._zoneHit(at, scale);
    if (zone !== null) return { kind: 'zone', index: zone, px: pointOf(zones(this._context)[zone].points[0]) };
    const scene = this._scene();
    const hit = hitTest(scene, at, grab(scale), MENU_HIT_KINDS);
    switch (hit?.kind) {
      case 'calibration': {
        const point = scene.calibrationPoints[hit.index];
        return point ? { kind: 'calibration', index: hit.index, px: point.px } : null;
      }
      case 'sensor':
        return { kind: 'sensor', id: hit.id };
    }
    const car = carUnderPointer(scene, at, grab(scale));
    return car ? { kind: 'car', id: car.id } : null;
  }

  async placeReferencePoint(px: Point, world: WorldPoint) {
    await this._record('place calibration point', { kind: 'layout' }, () => {
      this._writeLayout({ calibrationPoints: [...this._points(), { px, world }] });
    });
  }

  /** Writes nothing unless the point at `index` is still at `px`. */
  async editReferencePoint(index: number, px: Point, world: WorldPoint) {
    if (!this._pointIsStillAt(index, px)) return;
    await this._record('edit calibration point', { kind: 'layout' }, () => {
      const points = [...this._points()];
      points[index] = { ...points[index], world };
      this._writeLayout({ calibrationPoints: points });
    });
  }

  /**
   * Writes a sensor's id and name as one entry. `name` of `null` removes the
   * key. A refused id writes nothing: the dialog refuses it too, but the rule
   * must hold however the session is driven. The sensor's own id is never
   * refused.
   */
  async editSensor(id: string, fields: SensorFields) {
    const sensor = this.sensor(id);
    if (!sensor) return;

    const refusal = sensorIdRefusal(fields.id, {
      current: sensor.id,
      taken: this._sensors().map(other => other.id),
    });
    if (refusal !== null) return;

    const next = sensorId(fields.id);
    await this._record('edit sensor', { kind: 'layout' }, () => {
      this._writeLayout({
        sensors: this._sensors().map(other => {
          if (other.id !== id) return other;
          const edited: Sensor = { id: next, x: other.x, y: other.y };
          return fields.name === null ? edited : { ...edited, name: fields.name };
        }),
      });
    });
  }

  /** Deletes a menu's subject, if it is still there. A delete the rule refuses writes nothing. */
  async delete(subject: MenuSubject) {
    this._attempt();
    switch (subject.kind) {
      case 'calibration': {
        const { index } = subject;
        if (!this._pointIsStillAt(index, subject.px)) return;
        await this._record('delete calibration point', { kind: 'layout' }, () => {
          const points = [...this._points()];
          points.splice(index, 1);
          this._writeLayout({ calibrationPoints: points });
        });
        return;
      }
      case 'sensor': {
        const { id } = subject;
        if (!this.sensor(id)) return;
        await this._record('delete sensor', { kind: 'layout' }, () => {
          this._writeLayout({ sensors: this._sensors().filter(sensor => sensor.id !== id) });
        });
        return;
      }
      case 'track': {
        const { line } = subject;
        if (!this._trackNodeIsStillAt(line, 0, subject.px)) return;
        await this._deleteLine(line);
        return;
      }
      case 'track-click': {
        // A line keeps at least two clicks.
        const { line, index } = subject;
        const clicks = this._clickIsStillAt(subject);
        if (!clicks) return;
        if (clicks.length <= 2) {
          await this._deleteLine(line);
          return;
        }
        const chain = this._chain instanceof TrackChain && this._chain.line === line ? this._chain : null;
        if (chain) {
          await chain.remove(index);
          return;
        }
        await recordLine(this._context, 'delete click', line, withoutClick(clicks, index));
        return;
      }
      case 'checked':
        await this.removeCheckedPoint(subject.px);
        return;
      case 'zone': {
        const { index } = subject;
        const first = zones(this._context)[index]?.points[0];
        if (!first || !samePoint(first, subject.px)) return;
        const rest = zones(this._context).filter((_, i) => i !== index);
        await this._record('delete zone', { kind: 'layout' }, () => this._writeLayout({ zones: rest }));
        return;
      }
      case 'car': {
        // Nothing tells a label on background from one on a car still in the image, so
        // the image is no longer labeled complete (ADR 0011).
        const { id } = subject;
        const image = this.image;
        if (!image || !this.car(id)) return;
        await this._record('delete car', { kind: 'image', filename: image.filename }, () => {
          this._writeImage(image.filename, {
            labels: image.labels.filter(car => car.id !== id),
            labeledComplete: false,
          });
        });
        return;
      }
    }
  }

  /** Deletes the line of a click, if the click is still there. */
  async deleteLine(subject: MenuSubject & { kind: 'track-click' }) {
    if (!this._clickIsStillAt(subject)) return;
    await this._deleteLine(subject.line);
  }

  /**
   * Makes the gap a menu was opened on straight or free, as one entry, if the
   * line and the gap's mark are as they were. One the rule refuses writes
   * nothing.
   */
  async markGap(subject: MenuSubject & { kind: 'track' }, straight: boolean) {
    this._attempt();
    const { line, gap } = subject;
    const clicks = tracks(this._context)[line]?.clicks;
    if (!gap || !clicks || !this._trackNodeIsStillAt(line, 0, subject.px)) return;
    if ((clicks[gap.index]?.straight === true) !== gap.straight) return;
    const marked = clicks.map((p, i) => (i === gap.index ? markedClick(p, straight) : p));
    await recordLine(this._context, straight ? 'make straight' : 'make free', line, marked);
  }

  private async _deleteLine(line: number) {
    if (this._chain instanceof TrackChain && this._chain.line === line) this._chain = null;
    const lines = tracks(this._context).filter((_, i) => i !== line);
    await this._record('delete track', { kind: 'layout' }, () => this._writeLayout({ tracks: lines }));
  }

  /** `cls` is the full dotted class. */
  async reclassifyCar(id: string, cls: string) {
    const image = this.image;
    if (!image || !this.car(id)) return;
    await this._record('reclassify car', { kind: 'image', filename: image.filename }, () => {
      this._writeImage(image.filename, {
        labels: image.labels.map(car => (car.id === id ? edited({ ...car, class: cls }) : car)),
      });
    });
  }

  /**
   * The only place `labeled_complete` is written `true`, and only for a
   * person's click (ADR 0011).
   */
  async setComplete(complete: boolean) {
    const image = this.image;
    if (!image) return;
    await this._record(
      complete ? 'mark labeled complete' : 'mark labeling incomplete',
      { kind: 'image', filename: image.filename },
      () => this._writeImage(image.filename, { labeledComplete: complete })
    );
  }

  /**
   * Adds a checked point to the image on screen, as one entry. A point outside
   * the image goes to the nearest point of the image. Returns the point
   * written, or null with no image on screen.
   */
  async addCheckedPoint(at: Point, reason?: string): Promise<CheckedPoint | null> {
    const image = this.image;
    if (!image) return null;
    const { width, height } = this.archive.getManifest().camera.resolution;
    const point: CheckedPoint = {
      x: Math.min(Math.max(at.x, 0), width),
      y: Math.min(Math.max(at.y, 0), height),
      ...(reason === undefined ? {} : { reason }),
    };
    await this._record('add checked point', { kind: 'image', filename: image.filename }, () =>
      this._writeImage(image.filename, { checked: [...(image.checked ?? []), point] })
    );
    return point;
  }

  /**
   * Sets the reason of the checked point at pixel `at`, or removes it for
   * `null`, as one entry. Does nothing if no point is there.
   */
  async setCheckedReason(filename: string, at: Point, reason: string | null) {
    const image = this.archive.getImages().find(img => img.filename === filename);
    const point = image?.checked?.find(p => samePoint(p, at));
    if (!image || !point || (point.reason ?? null) === reason) return;
    const changed: CheckedPoint = { x: point.x, y: point.y, ...(reason === null ? {} : { reason }) };
    await this._record(
      reason === null ? 'remove checked point reason' : 'set checked point reason',
      { kind: 'image', filename },
      () => this._writeImage(filename, { checked: image.checked!.map(p => (p === point ? changed : p)) })
    );
  }

  /**
   * Removes the checked point at pixel `at` from the image on screen, as one
   * entry. Does nothing if no point is there.
   */
  async removeCheckedPoint(at: Point) {
    const image = this.image;
    if (!image?.checked?.some(p => samePoint(p, at))) return;
    await this._record('remove checked point', { kind: 'image', filename: image.filename }, () =>
      this._writeImage(image.filename, { checked: image.checked!.filter(p => !samePoint(p, at)) })
    );
  }

  /** Writes layout fields as one entry, named for the first one. */
  async editLayout(changes: LayoutSettings) {
    const field = Object.keys(changes)[0] ?? 'layout';
    await this._record(`edit ${field}`, { kind: 'layout' }, () => {
      const manifest = this.archive.getManifest();
      manifest.layout = { ...manifest.layout, ...changes };
    });
  }

  /** `undefined` removes the key: the field is optional and has no default. */
  async setCameraHeight(mm: number | undefined) {
    await this._record('edit camera height', { kind: 'layout' }, () => {
      const manifest = this.archive.getManifest();
      const calibration = { ...manifest.layout.calibration };
      if (mm === undefined) delete calibration.camera_height_mm;
      else calibration.camera_height_mm = mm;
      manifest.layout = { ...manifest.layout, calibration };
    });
  }

  /**
   * Adds an image at the end of the list and shows it. It may set
   * `camera.resolution` (`SPEC.md` § Images).
   */
  async addImage(filename: string, bytes: Uint8Array, size?: Size) {
    await this._addImages('add image', [{ filename, bytes, size }]);
  }

  /**
   * Adds a whole pick at the end of the list, in the order given, as one entry,
   * and shows the first.
   */
  async addImages(images: readonly AddedImage[]) {
    await this._addImages('add images', images);
  }

  private async _addImages(label: string, images: readonly AddedImage[]) {
    if (images.length === 0) return;
    const stored = this._storedFilenames(images);
    await this._record(label, { kind: 'images' }, async () => {
      // Asked before any of the pick lands: after the first, the archive holds one.
      const sizing = this._nothingPositioned() ? images.find(img => img.size)?.size : undefined;
      if (sizing) {
        this.archive.getManifest().camera.resolution = {
          width: sizing.width,
          height: sizing.height,
        };
      }
      for (const [i, image] of images.entries()) {
        await this.archive.addImage(stored[i], image.bytes);
      }
    });
    this.selectImage(stored[0]);
  }

  /**
   * The path each image is stored under: its own name, which the corpus is
   * indexed by outside this program, or a generated one where that is taken.
   * `R49Archive.addImage` on a taken name keeps the old image's labels.
   */
  private _storedFilenames(images: readonly AddedImage[]): string[] {
    const taken = new Set(this.archive.getImages().map(img => img.filename));
    return images.map(({ filename }) => {
      const asked = `${IMAGES_FOLDER}${filename}`;
      const stored = taken.has(asked) ? `${IMAGES_FOLDER}${generatedFilename(filename)}` : asked;
      taken.add(stored);
      return stored;
    });
  }

  /**
   * The size an added image must be, or null while the next image sets
   * `camera.resolution` instead. The caller asks before it adds, and words the
   * refusal (`imageAdd.ts`).
   */
  get requiredImageSize(): Size | null {
    return this._nothingPositioned() ? null : this.archive.getManifest().camera.resolution;
  }

  /** Whether the next image sets `camera.resolution` (`SPEC.md` § Images). */
  private _nothingPositioned(): boolean {
    return (
      this.archive.getImages().length === 0 &&
      this._points().length === 0 &&
      this.archive.getSensors().length === 0
    );
  }


  /**
   * Deletes an image. Deleting the one on screen shows its neighbour. An image
   * whose bytes cannot be read stays, with a notice: undo could not bring it
   * back.
   */
  async deleteImage(filename: string) {
    if (filename === this.archive.getManifest().reference) {
      this._notify(REFERENCE_DELETE_MESSAGE);
      return;
    }
    // `retain` keeps the bytes, which removeImage drops, so the delete can be undone.
    try {
      await this._record('delete image', { kind: 'images' }, () => this.archive.removeImage(filename), {
        retain: [filename],
      });
    } catch (err) {
      console.error(`Failed to read ${filename}, so it was not deleted`, err);
      this._notify(`Could not read ${filename}, so it was not deleted.`);
    }
  }

  /**
   * Undoes one entry, first moving to a view and the image that show it. A live
   * chain takes every undo: at its start the chain ends and nothing is undone.
   * Refused while a drag is open.
   */
  async undo() {
    if (this._drag) return;
    if (this._chain?.atStart()) {
      this.endChain();
      return;
    }
    const entry = await this._apply(this.history.undoEntry, () => this.history.undo());
    this._changed(entry && { highlights: entry.highlights });
  }

  /** Redoes one entry, the same way. Ends a live chain first. Refused while a drag is open. */
  async redo() {
    if (this._drag) return;
    this._chain = null;
    const entry = await this._apply(this.history.redoEntry, () => this.history.redo());
    this._changed(entry && { highlights: entry.highlights });
  }

  /** Moves to a view and the image that show what `pending` changes, before `apply` lands it. */
  private async _apply(
    pending: HistoryEntry | null,
    apply: () => Promise<HistoryEntry | null>
  ): Promise<HistoryEntry | null> {
    const view = revealView(pending, this._view);
    if (view !== this._view) this._enterView(view);
    const target = revealTarget(pending);
    if (target) this._select(target);
    const entry = await apply();
    if (entry) this._marks = [];
    this._settle();
    return entry;
  }

  private async _placeSensor(px: Point): Promise<ClickResult> {
    const at = this._snap(px);
    if (!at) return NO_TRACK_NOTICE;
    await this._record('place sensor', { kind: 'layout' }, () => {
      this._writeLayout({
        sensors: [...this._sensors(), { id: make_id(SENSOR_NODE_ID), x: at.x, y: at.y }],
      });
    });
    return NONE;
  }

  private _beginGesture(hit: HitTarget, filename: string | undefined): HistoryGesture {
    switch (hit.kind) {
      case 'car-endpoint':
      case 'coupler':
        return this.history.beginGesture(
          hit.kind === 'coupler' ? 'move coupler' : 'move car endpoint',
          { kind: 'image', filename: filename! }
        );
      case 'sensor':
        return this.history.beginGesture('move sensor', { kind: 'layout' });
      case 'calibration':
        return this.history.beginGesture('move calibration point', { kind: 'layout' });
    }
  }

  /**
   * Moves every handle by the same `delta` from where it started, so coupled
   * ends stay on one pixel. With `snap`, a sensor or car end lands on the
   * nearest track, and stays where it is when none is near. The checked points
   * are left to the drag's release.
   */
  private _moveHandles(
    handles: readonly DragHandle[],
    filename: string | undefined,
    delta: Point,
    snap = true
  ) {
    const points = [...this._points()];
    const sensors = [...this._sensors()];
    const image = this.archive.getImages().find(img => img.filename === filename);
    const labels = image ? [...image.labels] : [];
    let movedLayout = false;
    let movedLabels = false;

    for (const handle of handles) {
      const to = dragTo(handle, delta);
      const at = snap && handle.ref.kind !== 'calibration' ? this._snap(to) : to;
      if (!at) continue;
      switch (handle.ref.kind) {
        case 'calibration': {
          const point = points[handle.ref.index];
          if (point) points[handle.ref.index] = { ...point, px: at };
          movedLayout = true;
          break;
        }
        case 'sensor': {
          const id = handle.ref.id;
          const index = sensors.findIndex(sensor => sensor.id === id);
          if (index >= 0) sensors[index] = { ...sensors[index], x: at.x, y: at.y };
          movedLayout = true;
          break;
        }
        case 'car-end': {
          const { id, end } = handle.ref;
          const index = labels.findIndex(label => label.id === id);
          if (index >= 0) {
            labels[index] = edited(end === 'p0' ? { ...labels[index], p0: at } : { ...labels[index], p1: at });
          }
          movedLabels = true;
          break;
        }
      }
    }

    if (movedLayout) this._writeLayout({ calibrationPoints: points, sensors });
    if (movedLabels && image) this._writeImage(image.filename, { labels }, false);
  }

  private _refuse(reason: Refusal) {
    this._refusal = reason;
    this._changed();
    this._notify(refusalText(reason));
  }

  private _notify(message: string) {
    for (const listener of this._noticeListeners) listener(message);
  }

  /** A click or an edit begins: the last refusal is over. */
  private _attempt() {
    if (!this._refusal) return;
    this._refusal = null;
    this._changed();
  }

  private async _record(
    label: string,
    target: HistoryTarget,
    mutate: () => unknown,
    options?: { retain?: string[] }
  ) {
    await this.history.record(label, target, mutate, options);
    this._changed();
  }

  /**
   * Replaces the parts given. No zones removes the key. A block whose two
   * sensors are not both among the sensors leaves the list, and a notice names
   * it.
   */
  private _writeLayout(changes: {
    calibrationPoints?: readonly ReferencePoint[];
    sensors?: readonly Sensor[];
    blocks?: readonly Block[];
    tracks?: readonly Track[];
    zones?: readonly ExclusionZone[];
  }) {
    if (changes.sensors || changes.blocks) {
      const sensors = [...(changes.sensors ?? this._sensors())];
      const ids = new Set(sensors.map(sensor => sensor.id));
      const listed = changes.blocks ?? this.archive.getBlocks();
      const blocks = listed.filter(block => blockSensorIds(block.name).every(id => ids.has(id)));
      this.archive.setSensors(sensors, blocks);
      for (const block of listed) if (!blocks.includes(block)) this._notify(blockLeftNotice(block.name));
    }
    if (!changes.calibrationPoints && !changes.tracks && !changes.zones) return;
    const manifest = this.archive.getManifest();
    manifest.layout = {
      ...manifest.layout,
      ...(changes.calibrationPoints
        ? { calibration: { ...manifest.layout.calibration, points: [...changes.calibrationPoints] } }
        : {}),
      ...(changes.tracks ? { tracks: [...changes.tracks] } : {}),
      ...(changes.zones ? { exclusion_zones: [...changes.zones] } : {}),
    };
    if (changes.zones?.length === 0) delete manifest.layout.exclusion_zones;
  }

  /**
   * Replaces the parts given of one image. No checked points removes the key.
   * `uncheck` is false during a drag, which removes checked points once, on
   * release.
   */
  private _writeImage(
    filename: string,
    changes: { labels?: readonly CarLabel[]; labeledComplete?: boolean; checked?: readonly CheckedPoint[] },
    uncheck = true
  ) {
    // `R49Archive` hands out each image live, so the change is made in place.
    const image = this.archive.getImages().find(img => img.filename === filename);
    if (!image) return;
    const before = image.labels;
    if (changes.labels) image.labels = [...changes.labels];
    if (changes.labeledComplete !== undefined) image.labeled_complete = changes.labeledComplete;
    if (changes.checked?.length) image.checked = [...changes.checked];
    else if (changes.checked) delete image.checked;
    if (changes.labels && uncheck) this._uncheck(filename, before);
  }

  /**
   * Removes the checked points in the box of a car label added, moved or
   * deleted since the labels were `before`: the box it had, or the box it has.
   */
  private _uncheck(filename: string, before: readonly CarLabel[]) {
    const image = this.archive.getImages().find(img => img.filename === filename);
    if (!image?.checked) return;
    const scene = { ...this._scene(), cars: changedLabels(before, image.labels) };
    const kept = image.checked.filter(p => !carCovering(scene, p));
    if (kept.length < image.checked.length) this._writeImage(filename, { checked: kept });
  }

  /**
   * Brings the session's own state in step with the manifest, which an undo or
   * a drag can change under it.
   */
  private _settle() {
    if (this._gated(this._tool)) {
      this._tool = this.tools[0].tool;
      this._endChainAndMarks();
    }
    const image = this.image;
    if (this._view !== 'setup') {
      if (image?.filename !== this._filename) this._filename = image?.filename ?? null;
      if (image) this._index = this.imageIndex;
    }
    if (this._chain && !this._chain.settle()) this._chain = null;
  }

  private _endChainAndMarks() {
    this._chain = null;
    this._marks = [];
    this._blockStart = null;
  }

  private _changed(reveal: Reveal | null = null) {
    this._settle();
    for (const listener of this._listeners) listener(reveal);
  }

  /** Whether `tool` needs a DPT that does not resolve. */
  private _gated(tool: EditorTool): boolean {
    return TOOLS.some(spec => spec.tool === tool && spec.needsDpt) && !this.calibrated;
  }

  /** What a pointer can land on: only what the view edits. */
  private _scene(): HitScene {
    const manifest = this.archive.getManifest();
    const setup = this._view === 'setup';
    return {
      cars: setup ? [] : this.image?.labels ?? [],
      sensors: setup ? this.archive.getSensors() : [],
      calibrationPoints: setup ? manifest.layout.calibration.points : [],
      dpt: getDPT(manifest),
    };
  }

  private _points(): readonly ReferencePoint[] {
    return this.archive.getManifest().layout.calibration.points;
  }

  private _sensors(): readonly Sensor[] {
    return this.archive.getSensors();
  }

  private _clickHit(at: Point, scale: number): ClickHit | null {
    if (this._tool !== 'track' || this._gated('track')) return null;
    return clickHitAt(tracks(this._context), at, scale);
  }

  private _zonePointHit(at: Point, scale: number): ZonePointHit | null {
    return this._tool === 'zone' ? zonePointAt(zones(this._context), at, scale) : null;
  }

  private _zoneHit(at: Point, scale: number): number | null {
    return this._tool === 'zone' ? zoneAt(zones(this._context), at, scale) : null;
  }

  private _trackHit(at: Point, scale: number): TrackHit | null {
    if (this._tool !== 'track' || this._gated('track')) return null;
    return trackHitAt(tracks(this._context), at, scale);
  }

  /**
   * `at` on the nearest track within {@link SNAP_TRACK_WIDTHS} track
   * widths, in whole pixels, or null when none is that near. With no DPT there
   * is no track width, and `at` is kept.
   */
  private _snap(at: Point): Point | null {
    const dpt = getDPT(this.archive.getManifest());
    if (dpt === null) return pixel(at);
    const on = nearestOnTrack(tracks(this._context), at, SNAP_TRACK_WIDTHS * trackWidthPx(dpt));
    return on && pixel(on);
  }

  /** Where a ruler mark clicked at `at` lands (`SPEC.md` § The ruler). */
  private _mark(at: Point, scale: number, dpt: number): Mark {
    const hit = hitTest(this._scene(), at, grab(scale), ['sensor']);
    const from = (hit?.kind === 'sensor' && this.sensor(hit.id)) || at;
    const lines = tracks(this._context);
    const reach = SNAP_TRACK_WIDTHS * trackWidthPx(dpt);
    const on = placeOnTrack(lines, from);
    if (!on || on.distance > reach) return { at: { x: from.x, y: from.y }, on: null };
    return { at: on.point, on: { track: lines[on.track], along: on.along } };
  }

  /** Lines and nodes have no id. */
  private _trackNodeIsStillAt(line: number, node: number, px: Point): boolean {
    const n = tracks(this._context)[line]?.nodes[node];
    return n !== undefined && samePoint(n, px);
  }

  /**
   * The clicks of the subject's line, or null if the click is no longer at its
   * pixel: clicks have no id.
   */
  private _clickIsStillAt(subject: MenuSubject & { kind: 'track-click' }): readonly Click[] | null {
    const clicks = tracks(this._context)[subject.line]?.clicks;
    const click = clicks?.[subject.index];
    return click && samePoint(click, subject.px) ? clicks : null;
  }

  /** Points have no id. */
  private _pointIsStillAt(index: number, px: Point): boolean {
    const point = this._points()[index];
    return point !== undefined && samePoint(point.px, px);
  }
}

const CHAIN_TOOLS: Partial<Record<EditorTool, ChainTool>> = { car: carTool, track: trackTool, zone: zoneTool };

/**
 * The labels added, moved or deleted between `before` and `after`. A moved one
 * is there twice, as each side has it.
 */
function changedLabels(before: readonly CarLabel[], after: readonly CarLabel[]): CarLabel[] {
  const moved = (car: CarLabel, other: readonly CarLabel[]) => {
    const match = other.find(o => o.id === car.id);
    return !match || !samePoint(match.p0, car.p0) || !samePoint(match.p1, car.p1);
  };
  return [...before.filter(car => moved(car, after)), ...after.filter(car => moved(car, before))];
}

function pointOf(node: Point): Point {
  return { x: node.x, y: node.y };
}
