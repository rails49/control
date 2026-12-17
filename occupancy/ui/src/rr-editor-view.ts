import { LitElement, html, css } from 'lit';
import { customElement, property, query, state } from 'lit/decorators.js';
import { CHECKED_REASONS, getDPT } from '@rails49/r49';
import type { Image, ManifestData, Point } from '@rails49/r49';
import { addPickedFiles } from './imageAdd.js';
import type {
  ClickResult,
  Drag,
  EditSession,
  MenuSubject,
  Reveal,
  RulerView,
} from './editSession.js';
import { NEW_ARCHIVE_MESSAGE } from './editSession.js';
import {
  boundsOfPoints,
  isClick,
  panZoomRect,
  rectBetween,
  revealZoom,
  samePoint,
  wheelZoomFactor,
  wheelZoomRect,
  zoomRectFromDrag,
  CLICK_SLOP_SCREEN_PX,
} from './geometry.js';
import type { FrameSize, Rect, Size } from './geometry.js';
import type { PendingCar } from './carMarker.js';
import type { Track } from './track.js';
import { trackHint } from './trackHint.js';
import { zoneHint } from './zoneChain.js';
import type { TrackCues } from './trackMarker.js';
import { isInsideOpenDialog, isTypingTarget } from './keyboard.js';
import type { RulerDrawing } from './rulerMarker.js';
import type { BlockDrawing } from './blockMarker.js';
import { FINDING_COLOR, FindingsStepper, queuedFindingBounds, sameFinding } from './findingsQueue.js';
import type { FindingsFiles, QueuedFinding } from './findingsQueue.js';
import type { FindingsFileSummary, FindingsReasonDetail, FindingsStepDetail } from './rr-findings-queue.js';
import type { CountRow } from './statisticsTable.js';
import { classChoices, rootClass } from './vocabulary.js';
import type { ClassChoice } from './vocabulary.js';
import { lookTheme, TURN_HEIGHT_PX } from '@rails49/look';
import type { HistoryHighlight } from './history.js';
import { HIGHLIGHT_DURATION_MS } from './highlight.js';
import { makeThumbnail } from './thumbnail.js';
import type {
  ViewerContextMenuDetail,
  ViewerDoubleClickDetail,
  ViewerHighlight,
  ViewerMediaFrameDetail,
  ViewerPointerDetail,
  ViewerWheelDetail,
  ViewerViewportDetail,
} from './rr-viewer.js';
import type { CalibrationCommitDetail, RRCalibrationDialog } from './rr-calibration-dialog.js';
import type { SensorCommitDetail, RRSensorDialog } from './rr-sensor-dialog.js';
import type { BlockCommitDetail, RRBlockDialog } from './rr-block-dialog.js';
import { blockLabel, blockSensorIds } from './block.js';
import type { BlockEnd } from './block.js';
import type {
  ContextMenuItem,
  ContextMenuSelectDetail,
  RRContextMenu,
} from './rr-context-menu.js';

import '@shoelace-style/shoelace/dist/components/checkbox/checkbox.js';
import '@shoelace-style/shoelace/dist/components/icon-button/icon-button.js';
import '@shoelace-style/shoelace/dist/components/input/input.js';
import '@shoelace-style/shoelace/dist/components/tooltip/tooltip.js';
import type { SlCheckbox, SlInput } from '@shoelace-style/shoelace';
import './rr-viewer.js';
import './rr-thumbnail-bar.js';
import './rr-calibration-dialog.js';
import './rr-sensor-dialog.js';
import './rr-block-dialog.js';
import './rr-context-menu.js';
import './rr-findings-queue.js';

/** What the calibration dialog is opened on. */
type PendingCalibration = Extract<
  ClickResult,
  { kind: 'place-reference-point' } | { kind: 'edit-reference-point' }
>;

const CALIBRATION_ITEMS: readonly ContextMenuItem[] = [
  { id: 'delete', label: 'Delete calibration point' },
];

const SENSOR_ITEMS: readonly ContextMenuItem[] = [
  { id: 'edit', label: 'Edit sensor…' },
  { id: 'delete', label: 'Delete sensor' },
];

/** The ends of a block to make, or the name of a block to rename. */
type PendingBlock = { readonly ends: readonly [BlockEnd, BlockEnd] } | { readonly rename: string };

/** Removing a block leaves both its sensors. */
const BLOCK_SENSOR_ITEMS: readonly ContextMenuItem[] = [
  ...SENSOR_ITEMS,
  { id: 'rename-block', label: 'Rename block…' },
  { id: 'remove-block', label: 'Remove block' },
];

/** Prefix of a row that sets the car's class: `reclassify:<class>`. */
const RECLASSIFY_ROW_PREFIX = 'reclassify:';

/** Prefix of a row that only opens a submenu. The row in it that chooses the same class has the other. */
const RECLASSIFY_GROUP_ROW_PREFIX = 'reclassify-group:';

/** Null for any other row. */
function classOfReclassifyRow(id: string): string | null {
  if (!id.startsWith(RECLASSIFY_ROW_PREFIX)) return null;
  return id.slice(RECLASSIFY_ROW_PREFIX.length) || null;
}

/**
 * The class taxonomy as rows. A class with subtypes opens a submenu, whose
 * first row is the class itself: a row that opens something cannot be chosen.
 */
function reclassifyItems(choices: readonly ClassChoice[]): ContextMenuItem[] {
  return choices.map(choice => {
    const id = `${RECLASSIFY_ROW_PREFIX}${choice.class}`;
    if (choice.children.length === 0) return { id, label: choice.name };
    return {
      id: `${RECLASSIFY_GROUP_ROW_PREFIX}${choice.class}`,
      label: choice.name,
      items: [{ id, label: `${choice.name} (unspecified)` }, ...reclassifyItems(choice.children)],
    };
  });
}

/** No reclassify row where the root class has no subtypes. */
function carItems(): ContextMenuItem[] {
  const choices = classChoices();

  const items: ContextMenuItem[] = [{ id: 'delete', label: 'Delete' }];
  if (choices.length > 0) {
    items.push({
      id: `${RECLASSIFY_GROUP_ROW_PREFIX}${rootClass()}`,
      label: 'Reclassify car',
      items: reclassifyItems(choices),
    });
  }
  return items;
}

/** `block` is the block a sensor subject is an end of, or null. */
function itemsFor(subject: MenuSubject, block: string | null): readonly ContextMenuItem[] {
  switch (subject.kind) {
    case 'calibration':
      return CALIBRATION_ITEMS;
    case 'sensor':
      return block === null ? SENSOR_ITEMS : BLOCK_SENSOR_ITEMS;
    case 'car':
      return carItems();
    case 'track': {
      const line = { id: 'delete', label: 'Delete line' };
      if (!subject.gap) return [line];
      const mark = subject.gap.straight
        ? { id: 'make-free', label: 'Make free' }
        : { id: 'make-straight', label: 'Make straight' };
      return [mark, line];
    }
    case 'track-click':
      return [
        { id: 'delete', label: 'Delete click' },
        { id: 'delete-line', label: 'Delete line' },
      ];
    case 'zone':
      return [{ id: 'delete', label: 'Delete zone' }];
    case 'checked':
      return [
        { id: 'delete', label: 'Remove checked point' },
        {
          id: 'reason-group',
          label: 'Reason',
          items: [
            ...CHECKED_REASONS.map(reason => ({ id: `${REASON_ROW_PREFIX}${reason}`, label: reason })),
            { id: 'no-reason', label: 'No reason' },
          ],
        },
      ];
  }
}

/** Prefix of a row that sets a checked point's reason: `reason:<reason>`. */
const REASON_ROW_PREFIX = 'reason:';

/** A left click, a touch or a pen tip. Not for a `pointermove`, whose `button` is -1 whatever is held. */
function isPrimaryButton(event: PointerEvent): boolean {
  return event.button <= 0;
}

/** A drag that changes the view and writes nothing to the archive. */
type ViewGesture = 'zoom-rect' | 'pan';

/** One press, its moves and its end. */
interface LiveGesture {
  /** A second finger has another, and is ignored. */
  readonly pointerId: number;
  /** The press in image pixels. */
  readonly origin: Point;
  /** The press in client pixels, for a pan, which moves what image pixels are measured through. */
  readonly originClient: Point;
  /** Image pixels per screen pixel at the press. */
  readonly scale: number;
  /** Held at the press. A click does not read it. */
  readonly shiftKey: boolean;
  /** The zoom at the press, which a pan moves. */
  readonly zoomAt: Rect | null;
  /** Null for a click or the drag of an object. */
  view: ViewGesture | null;
  /** Null unless an object is dragged. */
  drag: Drag | null;
  /** Set once the pointer leaves the click slop, and kept: a drag back to its start is no click. */
  dragging: boolean;
}

/** A notice for `rr-app` to toast. */
export interface NotifyDetail {
  /** Plain text. */
  readonly message: string;
  /** In ms. The toast stays until closed when absent. */
  readonly duration?: number;
}

/** Blob URLs: `full` for the viewer, `thumbnail` for the strip, null until it is made. */
interface ImageUrls {
  full: string;
  thumbnail: string | null;
}

/** Empties `full`, which marks the pair as revoked. */
function revokeImageUrls(urls: ImageUrls) {
  URL.revokeObjectURL(urls.full);
  if (urls.thumbnail) URL.revokeObjectURL(urls.thumbnail);
  urls.full = '';
  urls.thumbnail = null;
}

/** How long a notice from the session stays up. */
const NOTICE_MS = 3000;

function unreadNotice(filenames: readonly string[]): string {
  const what = filenames.length === 1 ? 'image' : 'images';
  return `Could not read ${filenames.length} ${what}: ${filenames.join(', ')}`;
}

/** `rr-app` toasts it too. */
export const READ_ONLY_MESSAGE = 'This occupancy service does not accept changes.';

/**
 * An archive's images with what is authored on them, for Setup, Label and
 * Review. It turns pointer, dialog and menu events into calls on an
 * `EditSession`, which holds the editing rules and their state. This element
 * holds only what is for display (ADR 0017).
 *
 * @fires rr-notify - A refused click, images that could not be read or added, or a notice from the session. Detail: {@link NotifyDetail}
 * @fires rr-frame-capture - The camera button was pressed. No detail.
 */
@customElement('rr-editor-view')
export class RREditorView extends LitElement {
  /** Null with no archive open. */
  @property({ attribute: false }) session: EditSession | null = null;
  /** Whether the service's last answer carried a frame, which enables the camera button. */
  @property({ attribute: false }) cameraReady = false;
  /** Turns authoring off. Zoom and pan stay. */
  @property({ attribute: false }) readOnly = false;
  /** Whether Label has the camera button. False on a corpus archive. */
  @property({ attribute: false }) capturable = true;
  /** Shown with no archive open, or null for the editor's own sentence. */
  @property({ attribute: false }) emptyMessage: string | null = null;
  @property({ attribute: false }) findingsFiles: FindingsFiles = {
    predictions: null,
    scoredPositions: null,
  };
  /** Why the last findings file was refused, or null. */
  @property({ attribute: false }) findingsRefusal: string | null = null;
  /** The statistics row that narrows the findings to its own, or null. */
  @property({ attribute: false }) findingsRow: CountRow | null = null;
  /** By filename. */
  @state() private _imageUrls: Map<string, ImageUrls> = new Map();
  /** Set while the image on screen has another shape than `camera.resolution`. */
  @state() private _frameMismatch: ViewerMediaFrameDetail | null = null;
  /**
   * Images that could not be read, or that the archive has no bytes for. None is
   * asked for again until its name leaves the archive.
   */
  private _unreadable = new Set<string>();
  /**
   * The session a read pass runs for, or null. Not a flag: a pass that still
   * waits on an archive since replaced must not hold up the next session's.
   */
  private _reading: EditSession | null = null;
  private _unsubscribe: (() => void) | null = null;
  private _unsubscribeNotices: (() => void) | null = null;
  /** What the dialog was last opened on. Cleared by a commit, and not by a cancel. */
  private _pendingCalibration: PendingCalibration | null = null;
  /** As {@link _pendingCalibration}. */
  private _pendingSensor: { readonly id: string } | null = null;
  /** As {@link _pendingCalibration}. */
  private _pendingBlock: PendingBlock | null = null;
  /** The press in flight, or null. */
  private _gesture: LiveGesture | null = null;
  /** What the menu was last opened on. Cleared by a choice, and not by a dismissal. */
  private _menuSubject: MenuSubject | null = null;
  /** Where the pointer last was while a car chain is live, in whole image pixels. */
  @state() private _cursor: Point | null = null;
  /** Where the pointer last was under the track tool. Null once it leaves the image. */
  @state() private _trackPointer: { readonly at: Point; readonly scale: number } | null = null;
  /** As typed, so that a re-render keeps a half-typed number. */
  @state() private _rulerHeightText = '';
  /**
   * What an undo or a redo changed, while it glows. Resolved on every render, so
   * that a later edit cannot light another object.
   */
  @state() private _highlight: readonly HistoryHighlight[] | null = null;
  private _highlightTimer: ReturnType<typeof setTimeout> | null = null;
  /** The part of the frame on screen, or null for all of it. Kept from image to image. */
  @state() private _zoom: Rect | null = null;
  /** The rect being dragged out, or null. */
  @state() private _zoomPreview: Rect | null = null;
  /** In screen pixels. Zeros until the viewer has laid out. */
  private _viewport: Size = { width: 0, height: 0 };
  /** Null with no session. */
  private _stepper: FindingsStepper | null = null;
  private _unsubscribeStepper: (() => void) | null = null;
  /** The finding last zoomed to, so that the zoom moves only when the finding does. */
  private _framed: QueuedFinding | null = null;

  @query('rr-calibration-dialog') private _calibrationDialog!: RRCalibrationDialog;
  @query('rr-sensor-dialog') private _sensorDialog!: RRSensorDialog;
  @query('rr-block-dialog') private _blockDialog!: RRBlockDialog;
  @query('rr-context-menu') private _contextMenu!: RRContextMenu;

  static styles = [
    lookTheme,
    css`
    :host {
      display: flex;
      flex-grow: 1;
      height: 100%;
      overflow: hidden;
    }

    .main-content {
      flex-grow: 1;
      /* A flex item will not shrink below its content by default, and the
         thumbnail strip's content is a row of every image: without this a
         narrow window clips the photograph instead of letterboxing it. */
      min-width: 0;
      display: flex;
      flex-direction: column;
      background: var(--sl-color-neutral-0);
      position: relative;
    }

    /* The viewer and the controls drawn on top of it. Positioned, so the fit
       control is placed against the photograph rather than against the column
       of readout bars around it. */
    .viewer-wrap {
      position: relative;
      flex-grow: 1;
      /* A flex item will not shrink below its content by default, and the
         viewer's content is the photograph: without this the readout bars are
         pushed off the bottom of a short window. */
      min-height: 0;
    }

    rr-viewer {
      width: 100%;
      height: 100%;
    }

    /* Present only while zoomed (#44) — "show zoom bars as needed", applied to
       the one control there is. It sits on the glass; see _renderFitControl. */
    .fit-control {
      position: absolute;
      top: 0.5rem;
      right: 0.5rem;
      font-size: 1.5rem;
      background: rgba(0, 0, 0, 0.45);
      border-radius: 8px;
    }

    .fit-control::part(base) {
      color: white;
    }

    .fit-control::part(base):hover {
      color: var(--sl-color-neutral-100);
    }

    rr-thumbnail-bar {
      flex-shrink: 0;
    }

    .placeholder {
      padding: 2rem;
      color: var(--sl-color-neutral-500);
    }

    .frame-warning {
      flex-shrink: 0;
      padding: 0.5rem 1rem;
      font-family: var(--sl-font-mono);
      font-size: var(--sl-font-size-small);
      background: var(--sl-color-warning-100);
      color: var(--sl-color-warning-800);
      border-bottom: 1px solid var(--sl-color-neutral-200);
    }

    .frame-warning .detail {
      margin-left: 1.5rem;
    }

    .track-hint,
    .zone-hint,
    .ruler-bar,
    .read-only,
    .new-archive {
      flex-shrink: 0;
      padding: 0.5rem 1rem;
      font-size: var(--sl-font-size-small);
      background: var(--sl-color-neutral-100);
      color: var(--sl-color-neutral-700);
      border-bottom: 1px solid var(--sl-color-neutral-200);
    }

    .ruler-bar {
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }

    .ruler-bar sl-input {
      width: 7rem;
    }

    .findings-refusal {
      flex-shrink: 0;
      padding: 0.5rem 1rem;
      font-size: var(--sl-font-size-small);
      background: var(--sl-color-danger-100);
      color: var(--sl-color-danger-800);
      border-top: 1px solid var(--sl-color-neutral-200);
    }

    .ruler-bar .refusal {
      color: var(--sl-color-danger-800);
    }

    /* Directly above the thumbnail bar, whose badges are the same flag read for
       every other image. */
    .complete-bar {
      flex-shrink: 0;
      display: flex;
      align-items: center;
      gap: 1.5rem;
      padding: 0.5rem 1rem;
      font-size: var(--sl-font-size-small);
      background: var(--sl-color-neutral-100);
      color: var(--sl-color-neutral-700);
      border-top: 1px solid var(--sl-color-neutral-200);
    }

    .complete-bar .detail {
      color: var(--sl-color-neutral-600);
    }

    /* At look's turn height the rail lies down as a strip along the top of
     * the work pane (#42). The readout bars give back their vertical padding
     * at the same time: they wrap to two lines at this width and were the
     * other thing taking height from the viewer. */
    @media (max-height: ${TURN_HEIGHT_PX}px) {
      .frame-warning,
      .track-hint,
      .zone-hint,
      .ruler-bar,
      .complete-bar {
        padding: 0.3rem 1rem;
      }
    }
  `,
  ];

  protected willUpdate(changedProperties: Map<string, unknown>) {
    if (changedProperties.has('session')) {
      this._stepper = this.session && new FindingsStepper(this.session);
      this._listen();
      this._clearHighlight();
      this._frameMismatch = null;
      this._cursor = null;
      this._imageUrls.forEach(revokeImageUrls);
      this._imageUrls = new Map();
      this._unreadable = new Set();
      // A pass that still waits on the old archive must not hold up this one's.
      this._reading = null;
      this._fitZoom();
      this._framed = null;
      this._rulerHeightText = this.session ? String(this.session.ruler.heightMm) : '';
    }
    if (
      changedProperties.has('session') ||
      changedProperties.has('findingsFiles') ||
      changedProperties.has('findingsRow')
    ) {
      // Zooms to the first finding, as on a file just opened.
      const files = this.findingsFiles;
      const refused = this.findingsRefusal !== null;
      if (!refused && (files.predictions || files.scoredPositions)) this._framed = null;
      this._stepper?.setFiles(files, this.findingsRow?.filter ?? null, refused);
    }
    if (!this.session?.chain) this._cursor = null;
    this._frameFinding();
  }

  /** Zooms to the current finding where it is another one. A drag in progress puts it off until its end. */
  private _frameFinding() {
    if (this.session?.dragging) return;
    if (!this._stepper?.queue) {
      this._framed = null;
      return;
    }
    const finding = this._stepper.finding;
    if (!finding || sameFinding(finding, this._framed)) return;
    this._framed = finding;
    const manifest = this.session!.archive.getManifest();
    const dpt = getDPT(manifest);
    if (dpt !== null) {
      this._zoom = queuedFindingBounds(finding, dpt, manifest.camera.resolution);
    }
  }

  /** `selected` is true where the step went to another image. */
  private readonly _onStepperChange = (selected: boolean) => {
    if (selected) {
      this._clearHighlight();
      this._frameMismatch = null;
    }
    this.requestUpdate();
  };

  private _onFindingsStep(e: CustomEvent<FindingsStepDetail>) {
    this._stepper?.step(e.detail.delta);
  }

  /** The person says the current finding's label is right. */
  private async _onFindingsCheck() {
    if (this.readOnly) return;
    await this._stepper?.check();
  }

  /** The reason goes to the point the last check set. */
  private async _onFindingsReason(e: CustomEvent<FindingsReasonDetail>) {
    if (this.readOnly) return;
    await this._stepper?.reason(e.detail.reason);
  }

  private _renderFindings() {
    const refusal = this.findingsRefusal
      ? html`<div class="findings-refusal">${this.findingsRefusal}</div>`
      : '';
    const stepper = this._stepper;
    const queue = stepper?.queue;
    if (!stepper || !queue) return refusal;
    const { predictions, scoredPositions } = this.findingsFiles;
    const files: FindingsFileSummary[] = [];
    if (predictions) {
      const elsewhere = queue.predictionsElsewhere;
      files.push({ name: 'Predictions', r49Commit: predictions.r49Commit, elsewhere });
    }
    if (scoredPositions) {
      const elsewhere = queue.scoredPositionsElsewhere;
      files.push({ name: 'Scored positions', r49Commit: scoredPositions.r49Commit, elsewhere });
    }
    const finding = stepper.finding;
    const { position, total } = stepper.position;
    return html`${refusal}<rr-findings-queue
      .finding=${finding}
      .position=${position}
      .total=${total}
      .files=${files}
      .hiddenByChecked=${queue.hiddenByChecked}
      .canPrevious=${stepper.canStep(-1)}
      .canNext=${stepper.canStep(1)}
      .canCheck=${finding !== null && !this.readOnly}
      .rowLabel=${this.findingsRow?.label ?? null}
      @rr-findings-step=${this._onFindingsStep}
      @rr-findings-check=${this._onFindingsCheck}
      @rr-findings-reason=${this._onFindingsReason}
    ></rr-findings-queue>`;
  }

  /** What the viewer draws for the current finding: its box and a missed label's ink, or its stretch. */
  private _findingInks(labels: readonly { readonly id: string }[]) {
    const finding = this._stepper?.finding;
    const none = { detections: [], detectionInks: [], carInks: [], stretch: null };
    if (!finding) return none;
    const ink = FINDING_COLOR[finding.kind];
    if (finding.model === 'classifier') {
      return { ...none, stretch: { points: finding.positions.map(p => p.point), ink } };
    }
    const detection = finding.match.detection;
    const missed = finding.kind === 'missed' ? finding.match.label?.id : undefined;
    return {
      detections: detection ? [detection] : [],
      detectionInks: [ink],
      carInks: labels.map(label => (label.id === missed ? ink : null)),
      stretch: null,
    };
  }

  updated() {
    void this._syncImageUrls();
  }

  connectedCallback() {
    super.connectedCallback();
    // On the window: the viewer takes no focus, so a key pressed over it goes to
    // the body.
    window.addEventListener('keydown', this._onKeyDown);
    if (this.hasUpdated) this._listen();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener('keydown', this._onKeyDown);
    this._unsubscribe?.();
    this._unsubscribe = null;
    this._unsubscribeStepper?.();
    this._unsubscribeStepper = null;
    this._unsubscribeNotices?.();
    this._unsubscribeNotices = null;
    // An open drag would hold undo shut until the archive is replaced.
    if (this._gesture) void this._endGesture(this._gesture);
    this._clearHighlight();
  }

  private _listen() {
    this._unsubscribe?.();
    this._unsubscribe = this.session?.subscribe(this._onSessionChange) ?? null;
    this._unsubscribeStepper?.();
    this._unsubscribeStepper = this._stepper?.subscribe(this._onStepperChange) ?? null;
    this._unsubscribeNotices?.();
    this._unsubscribeNotices = this.session?.subscribeNotices(message => this._notify(message, NOTICE_MS)) ?? null;
  }

  private readonly _onSessionChange = (reveal: Reveal | null) => {
    if (reveal) this._showHighlight(reveal.highlights);
    this.requestUpdate();
  };

  private _images(): readonly Image[] {
    return this.session?.archive.getImages() ?? [];
  }

  /**
   * Makes each image's blob URLs and revokes those of images that are gone
   * (`docs/UI.md` § An image is read when it is needed, and a read can fail). One
   * pass runs at a time: this is called after every render, and asks for renders
   * itself.
   */
  private async _syncImageUrls() {
    const session = this.session;
    if (!session) return;
    const filenames = new Set(this._images().map(image => image.filename));
    let changed = false;
    for (const [filename, urls] of this._imageUrls) {
      if (filenames.has(filename)) continue;
      revokeImageUrls(urls);
      this._imageUrls.delete(filename);
      changed = true;
    }
    // So that an image stored later under the same name is read.
    for (const filename of this._unreadable) {
      if (!filenames.has(filename)) this._unreadable.delete(filename);
    }
    if (changed) this.requestUpdate();
    if (this._reading === session) return;

    this._reading = session;
    const made = new Map<ImageUrls, Blob>();
    const unread: string[] = [];
    try {
      for (;;) {
        const filename = this._nextToRead();
        if (filename === null) break;
        let data: Uint8Array | null;
        try {
          data = await session.archive.getImage(filename);
        } catch (err) {
          console.error(`Failed to read ${filename}`, err);
          // Checked first: the old archive's name must not go into the new one's
          // `_unreadable`.
          if (this.session !== session) return;
          this._unreadable.add(filename);
          unread.push(filename);
          continue;
        }
        if (this.session !== session) return;
        if (this._imageUrls.has(filename)) continue;
        if (!data) {
          // No bytes under the name is not a failed read, and gets no toast.
          this._unreadable.add(filename);
          continue;
        }
        const blob = new Blob([data as BlobPart], { type: 'image/jpeg' });
        const urls: ImageUrls = { full: URL.createObjectURL(blob), thumbnail: null };
        this._imageUrls.set(filename, urls);
        made.set(urls, blob);
        // After each one, so that the image on screen does not wait for the rest.
        this.requestUpdate();
      }
    } finally {
      // The next session's pass may hold it by now.
      if (this._reading === session) this._reading = null;
    }
    if (unread.length > 0) this._notify(unreadNotice(unread));

    for (const [urls, blob] of made) {
      const thumbnail = await makeThumbnail(blob).catch(() => blob);
      // Revoked while the thumbnail was made.
      if (urls.full === '') continue;
      urls.thumbnail = URL.createObjectURL(thumbnail);
      this.requestUpdate();
    }
  }

  /** The image on screen first. Asked before every read, so that a new selection goes next. */
  private _nextToRead(): string | null {
    const wanted = (filename: string) =>
      !this._imageUrls.has(filename) && !this._unreadable.has(filename);
    const shown = this.session?.image?.filename;
    if (shown !== undefined && wanted(shown)) return shown;
    return this._images().find(image => wanted(image.filename))?.filename ?? null;
  }

  /** Lights what an undo or a redo changed. With nothing left to light, it still clears the last glow. */
  private _showHighlight(highlights: readonly HistoryHighlight[]) {
    const { cars, sensors, calibration, trackClicks, blocks } = this._resolveHighlight(highlights);
    this._revealZoom(highlights);

    this._clearHighlight();
    if (cars.length + sensors.length + calibration.length + trackClicks.length + blocks.length === 0) return;

    this._highlight = highlights;
    this._highlightTimer = setTimeout(() => this._clearHighlight(), HIGHLIGHT_DURATION_MS);
  }

  /**
   * The highlights as the viewer takes them, without those of objects that are
   * gone. The viewer takes a calibration point by index, which is looked up on
   * every render since an edit renumbers the points.
   */
  private _resolveHighlight(highlights: readonly HistoryHighlight[]): ViewerHighlight {
    const cars: string[] = [];
    const sensors: string[] = [];
    const calibration: number[] = [];
    const trackClicks: Point[] = [];
    const blocks: string[] = [];
    const points = this.session?.archive.getManifest().layout.calibration.points ?? [];

    for (const highlight of highlights) {
      switch (highlight.kind) {
        case 'car':
          if (this.session?.car(highlight.id)) cars.push(highlight.id);
          break;
        case 'sensor':
          if (this.session?.sensor(highlight.id)) sensors.push(highlight.id);
          break;
        case 'calibration': {
          const index = points.findIndex(point => samePoint(point.px, highlight.px));
          if (index >= 0) calibration.push(index);
          break;
        }
        case 'track-click':
          if (this._trackClickIsAt(highlight.px)) trackClicks.push(highlight.px);
          break;
        case 'block':
          if (this._block(highlight.name)) blocks.push(highlight.name);
          break;
      }
    }

    return { cars, sensors, calibration, trackClicks, blocks };
  }

  /**
   * Moves the zoom to where it shows what an undo or a redo changed: the objects'
   * authored points, not the rectangle a car is drawn in.
   */
  private _revealZoom(highlights: readonly HistoryHighlight[]) {
    if (this._zoom === null) return;
    const frame = this._frame();
    if (!frame) return;
    this._zoom = revealZoom(this._zoom, boundsOfPoints(this._highlightPoints(highlights)), frame);
  }

  /** The authored points of what is highlighted, without objects that are gone. */
  private _highlightPoints(highlights: readonly HistoryHighlight[]): Point[] {
    const points: Point[] = [];
    const calibrationPoints = this.session?.archive.getManifest().layout.calibration.points ?? [];

    for (const highlight of highlights) {
      switch (highlight.kind) {
        case 'car': {
          const car = this.session?.car(highlight.id);
          if (car) points.push(car.p0, car.p1);
          break;
        }
        case 'sensor': {
          const sensor = this.session?.sensor(highlight.id);
          if (sensor) points.push({ x: sensor.x, y: sensor.y });
          break;
        }
        case 'calibration': {
          if (calibrationPoints.some(point => samePoint(point.px, highlight.px))) {
            points.push(highlight.px);
          }
          break;
        }
        case 'track-click':
          if (this._trackClickIsAt(highlight.px)) points.push(highlight.px);
          break;
        case 'block':
          points.push(...(this._block(highlight.name)?.points ?? []));
          break;
      }
    }
    return points;
  }

  private _trackClickIsAt(px: Point): boolean {
    return this.session?.tracks.some(track => track.clicks?.some(click => samePoint(click, px))) ?? false;
  }

  private _block(name: string) {
    return this.session?.blocks.find(block => block.name === name);
  }

  private _clearHighlight() {
    if (this._highlightTimer !== null) clearTimeout(this._highlightTimer);
    this._highlightTimer = null;
    this._highlight = null;
  }

  private _notify(message: string, duration?: number) {
    this.dispatchEvent(
      new CustomEvent<NotifyDetail>('rr-notify', {
        detail: duration === undefined ? { message } : { message, duration },
        bubbles: true,
        composed: true,
      })
    );
  }

  /** The glow and the frame warning belong to the image being left. */
  private _onImageSelect(e: CustomEvent) {
    const image = this._images()[e.detail.index];
    if (!image) return;
    this.session?.selectImage(image.filename);
    this._clearHighlight();
    this._frameMismatch = null;
  }

  private _onMediaFrame(e: CustomEvent<ViewerMediaFrameDetail>) {
    this._frameMismatch = e.detail.aspectMismatch ? e.detail : null;
  }

  private _onViewport(e: CustomEvent<ViewerViewportDetail>) {
    this._viewport = { width: e.detail.width, height: e.detail.height };
  }

  private _fitZoom() {
    this._zoom = null;
    this._zoomPreview = null;
  }

  /**
   * Escape clears the ruler's marks, else ends a live chain or drops the block
   * tool's first end, else fits the zoom. An Escape that closed the menu does not
   * arrive: `rr-context-menu` swallows it.
   */
  private readonly _onKeyDown = (event: KeyboardEvent) => {
    const session = this.session;
    if (session?.tool === 'ruler' && !isTypingTarget(event) && !isInsideOpenDialog(event)) {
      if (event.key === 'Backspace') {
        session.removeLastMark();
        return;
      }
      if (event.key === 'Escape' && session.markCount > 0) {
        session.clearMarks();
        return;
      }
    }
    if (event.key !== 'Escape') return;
    if (this.session?.chain || this.session?.blockStart) {
      // An Escape that closes a dialog is the dialog's.
      if (!isInsideOpenDialog(event)) this.session.endChain();
    } else if (this._zoom !== null) this._fitZoom();
  };

  private async _onImageAdd(e: CustomEvent) {
    const session = this.session;
    if (!session) return;
    const { source } = e.detail;

    if (source === 'camera') {
      this.dispatchEvent(new CustomEvent('rr-frame-capture', { bubbles: true, composed: true }));
    } else if (source === 'file') {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/jpeg,image/png';
      input.multiple = true;
      input.onchange = async (event: Event) => {
        const files = Array.from((event.target as HTMLInputElement).files ?? []);
        if (files.length === 0) return;
        const refusal = await addPickedFiles(session, files);
        if (refusal) this._notify(refusal);
      };
      input.click();
    }
  }

  private async _onImageDelete(e: CustomEvent) {
    const image = this._images()[e.detail.index];
    if (image) await this.session?.deleteImage(image.filename);
  }

  /** A press with the live gesture's own `pointerId` means that gesture's end was lost, so it is closed. */
  private _onViewerPointerDown(e: CustomEvent<ViewerPointerDetail>) {
    const event = e.detail.originalEvent;
    if (!isPrimaryButton(event)) return;

    if (this._gesture) {
      if (this._gesture.pointerId !== event.pointerId) return;
      void this._endGesture(this._gesture);
    }
    if (!this.session) return;

    this._gesture = {
      pointerId: event.pointerId,
      origin: e.detail.point,
      originClient: { x: event.clientX, y: event.clientY },
      scale: e.detail.imagePxPerScreenPx,
      shiftKey: event.shiftKey,
      zoomAt: this._zoom,
      view: null,
      drag: null,
      dragging: false,
    };
  }

  /** `camera.resolution`, or undefined with no session. */
  private _frame(): FrameSize | undefined {
    return this.session?.archive.getManifest().camera.resolution;
  }

  private _onViewerPointerMove(e: CustomEvent<ViewerPointerDetail>) {
    if (this.session?.chain?.tool === 'car') {
      this._cursor = { x: Math.round(e.detail.point.x), y: Math.round(e.detail.point.y) };
    }
    if (this.session?.tool === 'track') {
      this._trackPointer = { at: e.detail.point, scale: e.detail.imagePxPerScreenPx };
    }

    const gesture = this._current(e);
    if (!gesture) return;

    if (!gesture.dragging) {
      if (isClick(gesture.origin, e.detail.point, this._slop(gesture))) return;
      gesture.dragging = true;
      this._beginDrag(gesture);
    }
    this._applyDrag(gesture, e.detail);
  }

  private _onViewerPointerLeave() {
    this._trackPointer = null;
  }

  /**
   * Shift always draws a zoom rect. Otherwise an object under the press moves,
   * and empty image draws a zoom rect while unzoomed and pans while zoomed.
   */
  private _beginDrag(gesture: LiveGesture) {
    if (!gesture.shiftKey && !this.readOnly) {
      gesture.drag = this.session?.beginDrag(gesture.origin, gesture.scale) ?? null;
      if (gesture.drag) return;
    }
    gesture.view = gesture.shiftKey || gesture.zoomAt === null ? 'zoom-rect' : 'pan';
  }

  private _applyDrag(gesture: LiveGesture, detail: ViewerPointerDetail) {
    switch (gesture.view) {
      case 'zoom-rect':
        // Capped and clamped only on release.
        this._zoomPreview = rectBetween(gesture.origin, detail.point);
        return;
      case 'pan':
        this._panTo(gesture, detail);
        return;
      case null:
        gesture.drag?.move(detail.point);
        return;
    }
  }

  /** Measured in client pixels: a pan moves what image pixels are measured through. */
  private _panTo(gesture: LiveGesture, detail: ViewerPointerDetail) {
    const from = gesture.zoomAt;
    const frame = this._frame();
    if (!from || !frame) return;

    const delta = {
      x: (detail.originalEvent.clientX - gesture.originClient.x) * detail.imagePxPerScreenPx,
      y: (detail.originalEvent.clientY - gesture.originClient.y) * detail.imagePxPerScreenPx,
    };
    this._zoom = panZoomRect(from, delta, frame);
  }

  private _applyZoomRect(gesture: LiveGesture, detail: ViewerPointerDetail) {
    const frame = this._frame();
    if (!frame) return;
    this._zoom = zoomRectFromDrag(gesture.origin, detail.point, frame, this._viewport);
  }

  private _onViewerWheel(e: CustomEvent<ViewerWheelDetail>) {
    const { point, originalEvent } = e.detail;
    originalEvent.preventDefault();
    const frame = this._frame();
    if (!frame) return;
    const factor = wheelZoomFactor(originalEvent.deltaY, originalEvent.deltaMode);
    this._zoom = wheelZoomRect(this._zoom, point, factor, frame, this._viewport);
  }

  /** A drag that ends back inside the click slop is not a click. */
  private async _onViewerPointerUp(e: CustomEvent<ViewerPointerDetail>) {
    // One `pointerId` covers every mouse button, so another button's release can
    // come during a left drag.
    if (!isPrimaryButton(e.detail.originalEvent)) return;

    const gesture = this._current(e);
    if (!gesture) return;

    if (gesture.dragging) {
      if (gesture.view === 'zoom-rect') this._applyZoomRect(gesture, e.detail);
      else this._applyDrag(gesture, e.detail);
    }
    this._zoomPreview = null;
    await this._endGesture(gesture);
    if (gesture.dragging || !this.session || this.readOnly) return;
    if (!isClick(gesture.origin, e.detail.point, this._slop(gesture))) return;

    const result = await this.session.click(gesture.origin, gesture.scale, e.detail.originalEvent.altKey);
    const live = this.session.chain;
    this._cursor = live && { ...live.end };
    await this._answer(result);
  }

  private async _answer(result: ClickResult) {
    switch (result.kind) {
      case 'none':
        return;
      case 'notice':
        this._notify(result.message);
        return;
      case 'place-reference-point':
        this._pendingCalibration = result;
        await this._calibrationDialog.show();
        return;
      case 'edit-reference-point':
        this._pendingCalibration = result;
        await this._calibrationDialog.show(result.world, { mode: 'edit' });
        return;
      case 'edit-sensor':
        await this._openSensorDialog(result.id);
        return;
      case 'name-block':
        await this._openBlockDialog({ ends: result.ends }, result.name, result.ends.map(end => end.sensor));
        return;
    }
  }

  /** `own` is the sensor ids of the block's own ends, which its name may take. */
  private async _openBlockDialog(
    pending: PendingBlock,
    name: string | null,
    own: readonly (string | null)[]
  ) {
    const sensors = this.session?.archive.getSensors() ?? [];
    this._pendingBlock = pending;
    await this._blockDialog.show(name, { taken: sensors.map(sensor => sensor.id).filter(id => !own.includes(id)) });
  }

  private async _openSensorDialog(id: string) {
    const session = this.session;
    const sensor = session?.sensor(id);
    if (!session || !sensor) return;
    this._pendingSensor = { id };
    await this._sensorDialog.show(
      { id: sensor.id, name: sensor.name ?? null },
      { taken: session.archive.getSensors().map(other => other.id) }
    );
  }

  /** Puts back what moved, or the zoom a pan started from. */
  private async _onViewerPointerCancel(e: CustomEvent<ViewerPointerDetail>) {
    const gesture = this._current(e);
    if (!gesture) return;

    await gesture.drag?.cancel();
    if (gesture.view === 'pan') this._zoom = gesture.zoomAt;
    this._zoomPreview = null;
    await this._endGesture(gesture);
  }

  /** The browser's own menu is suppressed even where none opens here. */
  private async _onViewerContextMenu(e: CustomEvent<ViewerContextMenuDetail>) {
    e.detail.originalEvent.preventDefault();
    if (this._gesture || !this.session || this.readOnly) return;

    const subject = this.session.rightClick(
      e.detail.point,
      e.detail.imagePxPerScreenPx,
      Boolean(this._stepper?.queue)
    );
    this._menuSubject = null;
    this._contextMenu.hide();
    if (!subject) return;

    this._menuSubject = subject;
    await this._contextMenu.show(
      { x: e.detail.originalEvent.clientX, y: e.detail.originalEvent.clientY },
      itemsFor(subject, subject.kind === 'sensor' ? this.session.blockOf(subject.id) : null)
    );
  }

  /** Comes after its two clicks have run. */
  private _onViewerDoubleClick(e: CustomEvent<ViewerDoubleClickDetail>) {
    if (this.readOnly) return;
    this.session?.doubleClick(e.detail.point, e.detail.imagePxPerScreenPx);
  }

  private async _onContextMenuSelect(e: CustomEvent<ContextMenuSelectDetail>) {
    const subject = this._menuSubject;
    this._menuSubject = null;
    if (!subject || !this.session) return;

    const cls = classOfReclassifyRow(e.detail.id);
    if (cls !== null) {
      if (subject.kind === 'car') await this.session.reclassifyCar(subject.id, cls);
      return;
    }

    switch (e.detail.id) {
      case 'delete':
        await this.session.delete(subject);
        return;
      case 'delete-line':
        if (subject.kind === 'track-click') await this.session.deleteLine(subject);
        return;
      case 'make-straight':
      case 'make-free':
        if (subject.kind === 'track') await this.session.markGap(subject, e.detail.id === 'make-straight');
        return;
      case 'edit':
        if (subject.kind === 'sensor') await this._openSensorDialog(subject.id);
        return;
      case 'rename-block': {
        const block = subject.kind === 'sensor' ? this.session.blockOf(subject.id) : null;
        if (block !== null) await this._openBlockDialog({ rename: block }, block, blockSensorIds(block));
        return;
      }
      case 'remove-block': {
        const block = subject.kind === 'sensor' ? this.session.blockOf(subject.id) : null;
        if (block !== null) await this.session.removeBlock(block);
        return;
      }
      case 'no-reason':
        if (subject.kind === 'checked') await this._setReason(subject.px, null);
        return;
    }
    if (e.detail.id.startsWith(REASON_ROW_PREFIX) && subject.kind === 'checked') {
      await this._setReason(subject.px, e.detail.id.slice(REASON_ROW_PREFIX.length));
    }
  }

  private async _setReason(px: Point, reason: string | null) {
    const filename = this.session?.image?.filename;
    if (filename) await this.session!.setCheckedReason(filename, px, reason);
  }

  /** The end of a drag writes one entry for what moved, or none. */
  private async _endGesture(gesture: LiveGesture) {
    if (this._gesture === gesture) this._gesture = null;
    await gesture.drag?.end();
  }

  /** The gesture `e` belongs to, or null. */
  private _current(e: CustomEvent<ViewerPointerDetail>): LiveGesture | null {
    const gesture = this._gesture;
    if (!gesture || gesture.pointerId !== e.detail.originalEvent.pointerId) return null;
    return gesture;
  }

  private _slop(gesture: LiveGesture) {
    return { screenPx: CLICK_SLOP_SCREEN_PX, imagePxPerScreenPx: gesture.scale };
  }

  private async _onCompleteToggle(e: Event) {
    await this.session?.setComplete((e.target as SlCheckbox).checked);
  }

  private async _onCalibrationCommit(e: CustomEvent<CalibrationCommitDetail>) {
    const pending = this._pendingCalibration;
    this._pendingCalibration = null;
    if (!pending || !this.session) return;

    if (pending.kind === 'place-reference-point') {
      await this.session.placeReferencePoint(pending.px, e.detail.world);
    } else {
      await this.session.editReferencePoint(pending.index, pending.px, e.detail.world);
    }
  }

  private async _onSensorCommit(e: CustomEvent<SensorCommitDetail>) {
    const pending = this._pendingSensor;
    this._pendingSensor = null;
    if (!pending) return;
    await this.session?.editSensor(pending.id, e.detail);
  }

  private async _onBlockCommit(e: CustomEvent<BlockCommitDetail>) {
    const pending = this._pendingBlock;
    this._pendingBlock = null;
    if (!pending) return;
    if ('ends' in pending) await this.session?.makeBlock(pending.ends, e.detail.name);
    else await this.session?.renameBlock(pending.rename, e.detail.name);
  }

  private _renderFrameMismatch() {
    const m = this._frameMismatch;
    if (!m) return '';
    return html`<div class="frame-warning">
      Image is ${m.media.width}×${m.media.height}, archive declares
      ${m.frame.width}×${m.frame.height}
      <span class="detail">
        different shapes, so labels are drawn stretched onto this image and are
        approximate. Re-capture it at the declared resolution, or correct the archive's.
      </span>
    </div>`;
  }

  private _renderCompleteness(image: Image) {
    return html`<div class="complete-bar">
      <sl-checkbox
        ?checked=${image.labeled_complete}
        ?disabled=${this.readOnly}
        @sl-change=${this._onCompleteToggle}
      >
        Labeled complete
      </sl-checkbox>
      <span class="detail">
        No car in this image is unlabeled. Only complete images will be exported for training.
      </span>
    </div>`;
  }

  /**
   * Null with no car chain live. Before the pointer moves, both ends are the
   * anchor, which draws its handle alone.
   */
  private _pendingCar(): PendingCar | null {
    const session = this.session;
    const chain = session?.chain;
    if (!session || chain?.tool !== 'car') return null;
    const cursor = this._cursor;
    if (!cursor) return { anchor: chain.end, to: chain.end };
    const to = session.previewCar(cursor);
    return to ? { anchor: chain.end, to } : { anchor: chain.end, to: cursor, refused: true };
  }

  /** The line a chain traces or a drag changes, or null. */
  private _pendingTrack(): Track | null {
    const chain = this.session?.chain;
    if (chain?.tool === 'track') return chain.trace;
    const held = this.session?.heldLine ?? null;
    return held === null ? null : this.session!.tracks[held];
  }

  /** Without the line {@link _pendingTrack} gives. */
  private _tracks() {
    const chain = this.session?.chain;
    const line = chain?.tool === 'track' ? chain.line : this.session!.heldLine;
    return this.session!.tracks.filter((_, i) => i !== line);
  }

  /** Null under another tool, or while DPT does not resolve. Nothing follows the pointer during a press. */
  private _trackCues(manifest: ManifestData): TrackCues | null {
    const session = this.session!;
    if (session.tool !== 'track' || getDPT(manifest) === null) return null;
    const pointer = this._gesture ? null : this._trackPointer;
    return {
      tracing: session.chain?.tool === 'track',
      preview: pointer && session.previewTrack(pointer.at, pointer.scale),
      hover: pointer && session.hoverTrack(pointer.at, pointer.scale),
    };
  }

  /** While the preview follows the pointer, the refusal is that of a click there. */
  private _renderTrackHint(cues: TrackCues | null) {
    if (!cues) return '';
    const refusal = cues.preview ? cues.preview.refusal : this.session!.refusal;
    const trace = cues.tracing ? this._pendingTrack() : null;
    return html`<div class="track-hint">${trackHint(trace, refusal)}</div>`;
  }

  /** Null with no zone chain live. */
  private _pendingZone(): readonly Point[] | null {
    const chain = this.session?.chain;
    return chain?.tool === 'zone' ? chain.points : null;
  }

  /** Without the one being drawn. */
  private _zones() {
    const chain = this.session?.chain;
    const zone = chain?.tool === 'zone' ? chain.zone : null;
    return this.session!.zones.filter((_, i) => i !== zone);
  }

  private _renderZoneHint() {
    const session = this.session!;
    if (session.tool !== 'zone') return '';
    return html`<div class="zone-hint">${zoneHint(session.chain?.tool === 'zone')}</div>`;
  }

  /** A block with no length is marked. */
  private _blocks(): BlockDrawing[] {
    return this.session!.blocks.map(block => ({
      name: block.name,
      points: block.points,
      label: blockLabel(block),
      marked: block.reason !== null,
    }));
  }

  /** Null under another tool. */
  private _ruler(ruler: RulerView | null): RulerDrawing | null {
    if (!ruler) return null;
    const { marks, legs, totalMm, heightMm } = ruler;
    return { marks, legs, label: totalMm === null ? null : `${totalMm} mm at ${heightMm} mm` };
  }

  private _renderRulerBar(ruler: RulerView | null) {
    if (!ruler) return '';
    const { heightRefusal } = ruler;
    return html`<div class="ruler-bar">
      <span>Measure at height</span>
      <sl-input
        size="small"
        type="text"
        inputmode="decimal"
        aria-label="Height in mm"
        .value=${this._rulerHeightText}
        @sl-input=${this._onRulerHeight}
      ></sl-input>
      <span>mm</span>
      ${heightRefusal ? html`<span class="refusal">${heightRefusal}</span>` : ''}
    </div>`;
  }

  /** Text that does not start with a number changes nothing. */
  private _onRulerHeight(e: Event) {
    this._rulerHeightText = (e.target as SlInput).value;
    const mm = Number.parseFloat(this._rulerHeightText);
    if (Number.isFinite(mm)) this.session?.setRulerHeight(mm);
  }

  private _renderFitControl() {
    if (this._zoom === null) return '';
    // A phone has no Escape key.
    return html`<sl-tooltip content="Zoom to fit (Esc)" placement="left">
      <sl-icon-button
        class="fit-control"
        name="arrows-angle-contract"
        label="Zoom to fit"
        @click=${this._fitZoom}
      ></sl-icon-button>
    </sl-tooltip>`;
  }

  render() {
    const manifest = this.session?.archive.getManifest();
    const currentImage = this.session?.image;
    const src = currentImage ? this._imageUrls.get(currentImage.filename)?.full : null;
    const trackCues = this.session && manifest ? this._trackCues(manifest) : null;
    const ruler = this.session?.tool === 'ruler' ? this.session.ruler : null;
    const inks = this._findingInks(currentImage?.labels ?? []);
    const view = this.session?.view;
    const images = this._images();

    return html`
      <div class="main-content">
        ${!this.session || !manifest
          ? html`<div class="placeholder">
              ${this.emptyMessage ?? 'No archive loaded.'}
            </div>`
          : html`
            ${this.readOnly
              ? html`<div class="read-only">${READ_ONLY_MESSAGE}</div>`
              : ''}

            ${view === 'setup' && this.session.newArchive
              ? html`<div class="new-archive">${NEW_ARCHIVE_MESSAGE}</div>`
              : ''}

            ${this._renderFrameMismatch()}

            ${this._renderTrackHint(trackCues)}

            ${this._renderZoneHint()}

            ${this._renderRulerBar(ruler)}

            <div class="viewer-wrap">
              <rr-viewer
                .src=${src}
                .resolution=${manifest.camera.resolution}
                .calibrationPoints=${manifest.layout.calibration.points}
                .sensors=${this.session.archive.getSensors()}
                .sensorNames=${this.session.tool === 'sensor'}
                .cars=${view === 'setup' ? [] : currentImage?.labels ?? []}
                .carInks=${inks.carInks}
                .detections=${inks.detections}
                .detectionInks=${inks.detectionInks}
                .stretch=${inks.stretch}
                .checkedPoints=${this._stepper?.queue ? currentImage?.checked ?? [] : []}
                .pendingCar=${this._pendingCar()}
                .tracks=${this._tracks()}
                .pendingTrack=${this._pendingTrack()}
                .trackDetail=${this.session.tool === 'track'}
                .trackCues=${trackCues}
                .ruler=${this._ruler(ruler)}
                .zones=${this._zones()}
                .pendingZone=${this._pendingZone()}
                .zonePoints=${this.session.tool === 'zone'}
                .blocks=${view === 'setup' ? this._blocks() : []}
                .pendingBlock=${this.session.blockStart}
                .highlight=${this._highlight && this._resolveHighlight(this._highlight)}
                .zoom=${this._zoom}
                .zoomPreview=${this._zoomPreview}
                .dpt=${getDPT(manifest)}
                @rr-pointer-down=${this._onViewerPointerDown}
                @rr-pointer-move=${this._onViewerPointerMove}
                @rr-pointer-up=${this._onViewerPointerUp}
                @rr-pointer-cancel=${this._onViewerPointerCancel}
                @rr-pointer-leave=${this._onViewerPointerLeave}
                @rr-pointer-contextmenu=${this._onViewerContextMenu}
                @rr-pointer-dblclick=${this._onViewerDoubleClick}
                @rr-wheel=${this._onViewerWheel}
                @rr-media-frame=${this._onMediaFrame}
                @rr-viewport=${this._onViewport}
              ></rr-viewer>
              ${this._renderFitControl()}
            </div>

            ${view === 'review' ? this._renderFindings() : ''}

            ${view === 'label' && currentImage ? this._renderCompleteness(currentImage) : ''}

            ${view === 'setup'
              ? ''
              : html`<rr-thumbnail-bar
                  .images=${images.map(img => this._imageUrls.get(img.filename)?.thumbnail || '')}
                  .complete=${images.map(img => img.labeled_complete)}
                  .selectedIndex=${this.session.imageIndex}
                  .cameraDisabled=${!this.cameraReady}
                  .capturable=${this.capturable}
                  .readOnly=${this.readOnly}
                  .addable=${view === 'label'}
                  @rr-image-select=${this._onImageSelect}
                  @rr-image-add=${this._onImageAdd}
                  @rr-image-delete=${this._onImageDelete}
                ></rr-thumbnail-bar>`}

            <rr-calibration-dialog
              @rr-calibration-commit=${this._onCalibrationCommit}
            ></rr-calibration-dialog>

            <rr-sensor-dialog
              @rr-sensor-commit=${this._onSensorCommit}
            ></rr-sensor-dialog>

            <rr-block-dialog
              @rr-block-commit=${this._onBlockCommit}
            ></rr-block-dialog>

            <rr-context-menu
              @rr-context-menu-select=${this._onContextMenuSelect}
            ></rr-context-menu>
          `
        }
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'rr-editor-view': RREditorView;
  }
}
