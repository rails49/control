import { LitElement, html, css, nothing, type PropertyValues } from 'lit';
import { customElement, query, state } from 'lit/decorators.js';
import {
  R49Archive,
  MANIFEST_VERSION,
  calibrationFit,
  make_id,
  type CalibrationFit,
  type Layout,
  type ManifestData,
} from '@rails49/r49';
import '@rails49/look';
import '@rails49/look/look.css';
import { lookTheme, type LookViewDetail } from '@rails49/look';
import { missingLayoutMetadata, type MissingRequirement } from './requiredMetadata.js';
import { EditSession, type LayoutSettings } from './editSession.js';
import { revealTarget, revealView, type HistoryEntry } from './history.js';
import { ServiceFiles, postReference } from './serviceArchive.js';
import { ServiceSave, type SaveOutcome } from './serviceSave.js';
import {
  bringToMain,
  countFindings,
  loadFindings,
  loadStatistics,
  NO_MODEL_TAGS,
  openCorpusArchive,
  readCorpus,
  type Corpus,
  type CorpusRow,
  type ServedFindings,
} from './serviceCorpus.js';
import { isInsideOpenDialog, isTypingTarget } from './keyboard.js';
import { GATE_REASON } from './tools.js';
import { addPrepared, captureFilename } from './imageAdd.js';
import { imageSize } from './imageSize.js';
import type { Size } from './geometry.js';
import { LIVE_BASE, findService, readEtag, type FoundService } from './liveContract.js';
import { occupancyService } from './occupancyService.js';
import type { LiveSources, ServiceDetails } from './liveSources.js';
import { serviceCamera, type ServiceCamera } from './serviceCamera.js';
import { alignFrame } from './serviceAlign.js';
import { localTime } from './serviceTime.js';
import './rr-editor-view.js';
import { READ_ONLY_MESSAGE, type NotifyDetail } from './rr-editor-view.js';
import type { FindingsFiles } from './findingsQueue.js';
import './rr-corpus-list.js';
import type { CorpusOpenDetail } from './rr-corpus-list.js';
import './rr-statistics-table.js';
import type { StatisticsPickDetail } from './rr-statistics-table.js';
import type { CountRow, StatisticsTable } from './statisticsTable.js';
import './rr-live-view.js';
import type { DetailsChangeDetail } from './rr-live-view.js';
import './rr-live-rail.js';
import type { DetailsToggleDetail, RefusalChangeDetail } from './rr-live-rail.js';
import './rr-settings-dialog.js';
import type { RRSettingsDialog } from './rr-settings-dialog.js';
import './rr-reference-dialog.js';
import type { RRReferenceDialog } from './rr-reference-dialog.js';
import { setBasePath } from '@shoelace-style/shoelace/dist/utilities/base-path.js';
import '@shoelace-style/shoelace/dist/components/alert/alert.js';
import '@shoelace-style/shoelace/dist/components/icon/icon.js';

setBasePath('/shoelace');

/** In the rail's order. `_views` leaves out the ones not offered. */
const VIEW_MODES = [
  { mode: 'live', icon: 'camera-video-fill', label: 'Live' },
  { mode: 'setup', icon: 'sliders', label: 'Setup' },
  { mode: 'label', icon: 'image-fill', label: 'Label' },
  { mode: 'review', icon: 'list-check', label: 'Review' },
] as const;

export type ViewMode = (typeof VIEW_MODES)[number]['mode'];

/** How long the notice of a 412 shows before the page reloads. */
const RELOAD_MS = 3000;

const STALE_MESSAGE =
  'The archive was changed on another page. This page reloads, and the edits it had not saved are lost.';

const CREATED_ELSEWHERE_MESSAGE =
  "Another page created this railroad's archive first. This page reloads, and the edits it had not saved are lost.";

export const NO_SERVICE_MESSAGE =
  'This page found no occupancy service. The editor runs only as an occupancy service\'s page.';

export const NO_RAILROAD_MESSAGE =
  'No railroad is loaded on this occupancy service. Load one in control, then reload this page.';

export const NO_FRAME_MESSAGE =
  "The occupancy service's camera sends no picture, so no archive can be started. Reload this page once it does.";

export const REFERENCE_LOADING_MESSAGE = 'The archive with the new reference image is loading.';

export const REFERENCE_FAILED_MESSAGE =
  'The new reference image was taken, but its archive did not load. Reload this page to open it.';

/**
 * A new uncalibrated archive on `files`, at scale N, with `frame`, of size
 * `resolution`, as its reference image.
 */
async function freshArchive(
  files: ServiceFiles,
  name: string,
  frame: Uint8Array,
  resolution: Size
): Promise<R49Archive> {
  const archive = new R49Archive(files);
  const reference = captureFilename();
  archive.setManifest({
    version: MANIFEST_VERSION,
    id: make_id(),
    layout: {
      name,
      scale: 'N',
      calibration: { points: [] },
    },
    camera: { resolution },
    reference,
  });
  await archive.addImage(reference, frame);
  return archive;
}

const NO_FINDINGS_FILES: FindingsFiles = { predictions: null, scoredPositions: null };

const UNSAVED_MESSAGE = 'The edits on this archive are not saved yet, so no other archive was opened.';

/**
 * The page: look's band and rail around the view picked. It holds the session,
 * the archive's files and what saves them, and opens only archives on the
 * occupancy service (`docs/UI.md` § An occupancy service is found at `/live`
 * and read in one place). It has no properties and fires nothing.
 */
@customElement('rr-app')
export class RRApp extends LitElement {
  /** Null with no archive open. */
  @state() private _session: EditSession | null = null;
  @state() private _viewMode: ViewMode = 'setup';
  /** Whether the person has picked a view, which the check at page start then leaves alone. */
  private _viewChosen = false;

  @query('rr-settings-dialog') private _settingsDialog!: RRSettingsDialog;
  @query('rr-reference-dialog') private _referenceDialog!: RRReferenceDialog;

  /** The findings files the service serves. Null until they have loaded. */
  @state() private _findings: ServedFindings | null = null;
  /** The box's copy of the corpus, read on each switch to Review. Null before then, or with no copy. */
  @state() private _corpus: Corpus | null = null;
  /** Most findings first. Null while they are counted. */
  @state() private _corpusRows: CorpusRow[] | null = null;
  /** Null while it is counted, and undefined where it could not be read. */
  @state() private _statistics: StatisticsTable | null | undefined = null;
  /** The path of the corpus archive open. Null for the box's own, and with none open. */
  @state() private _corpusOpen: string | null = null;
  /** The statistics row that narrows the queue and the list, or null. */
  @state() private _picked: CountRow | null = null;
  /** {@link _corpusRows} for the row picked. */
  @state() private _pickedRows: CorpusRow[] | null = null;
  /** The files not yet sent, which kept the service from bringing the copy to `main`, or null. */
  @state() private _unsent: string[] | null = null;
  @state() private _bringing = false;

  /**
   * Null with no archive open. This, `_session` and `_corpusOpen` change
   * together, in {@link _open} and {@link _close}, or the band and the rail name
   * another archive than the one on screen (#1946).
   */
  @state() private _files: ServiceFiles | null = null;
  /** The number of the last request to open an archive. */
  private _asked = 0;
  /** The number of the request shown. An earlier one opens and closes nothing. */
  private _shown = 0;

  /** Null with no archive open. */
  private _serviceSave: ServiceSave | null = null;

  /**
   * Whether a frame is being added or a new reference image taken. One at a
   * time: two would interleave over one history entry.
   */
  private _addingFrame = false;

  /** Null until the check at page start finds a service. */
  @state() private _service: LiveSources | null = null;
  /** Whether the service last answered that the box has an archive. */
  @state() private _boxArchive = false;
  @state() private _noService = false;
  /** From the live view's last answer. Null before one, and from a failed one. */
  @state() private _liveDetails: ServiceDetails | null = null;
  @state() private _liveDetailsOpen = false;
  /** Why the last write from the live rail did not take, or null. */
  @state() private _liveRefusal: string | null = null;
  /**
   * Worked out again only where `manifest.layout` is another object, as it is
   * after every edit of the layout: in Live, each answer redraws the band.
   */
  private _checked: { layout: Layout; fit: CalibrationFit; missing: MissingRequirement[] } | null = null;

  /** Null until a service is found. */
  private _camera: ServiceCamera | null = null;
  private _watching = false;
  /** Whether the service's last answer carried a frame, which enables the camera button. */
  @state() private _cameraReady = false;

  /** Set by a 412. The reload then asks nothing and waits for no save. */
  private _reloading = false;
  /** What the editor says with no archive open, or null for its own sentence. */
  @state() private _emptyMessage: string | null = null;

  static styles = [
    lookTheme,
    css`
      :host {
        display: block;
        background: var(--sl-color-neutral-0);
        color: var(--sl-color-neutral-900);
      }

      main {
        display: flex;
        height: 100%;
        overflow: hidden;
      }

      .no-service {
        margin: auto;
        padding: var(--sl-spacing-large);
        color: var(--sl-color-neutral-700);
      }
    `,
  ];

  /** Shows `message` as text, never as HTML. */
  private _notify(message: string, variant: 'primary' | 'success' | 'danger' | 'warning' = 'primary', icon = 'info-circle', duration = 3000) {
    const alert = Object.assign(document.createElement('sl-alert'), { variant, closable: true, duration });
    const iconEl = Object.assign(document.createElement('sl-icon'), { slot: 'icon', name: icon });
    alert.append(iconEl, message);
    this.renderRoot.appendChild(alert);
    return alert.toast();
  }

  /** A child's notice. It stays until closed, unless its detail gives a `duration`. */
  private _onNotify(e: CustomEvent<NotifyDetail>) {
    this._notify(e.detail.message, 'warning', 'exclamation-triangle', e.detail.duration ?? Infinity);
  }

  connectedCallback() {
    super.connectedCallback();
    window.addEventListener('keydown', this._onKeyDown);
    window.addEventListener('beforeunload', this._onBeforeUnload);
    document.addEventListener('visibilitychange', this._onVisibilityChange);
    void this._lookForService();
  }

  /**
   * Finds the occupancy service and opens its archive. Goes to Live where the
   * box has one, unless a view was picked.
   */
  private async _lookForService() {
    const found = await findService();
    if (found === null) {
      this._noService = true;
      return;
    }
    const service = occupancyService();
    this._service = { frames: service, results: service };
    if (!this._viewChosen && found.kind === 'archive') this._viewMode = 'live';
    this._camera = serviceCamera();
    void loadFindings().then(findings => (this._findings = findings));
    await this._openBox(found, ++this._asked);
  }

  /**
   * Opens the box's own archive, as `found` describes it, for request `asked`.
   * What is open is saved again after the load, since it can be edited
   * meanwhile. It stays open where that save or the load fails, where a later
   * request is shown, and where it is the box's already.
   */
  private async _openBox(found: FoundService, asked: number) {
    this._boxArchive = found.kind === 'archive';
    const box = await this._loadBox(found);
    if (box === null || asked < this._shown) return;
    if (!this._boxOpen && !(await this._leave())) return;
    if (!this._claim(asked) || this._boxOpen) return;
    if (typeof box === 'string') {
      this._close(box);
      return;
    }
    const { archive, files, saved } = box;
    this._open(archive, { files, saved });
    if (saved) this._notify('Opened the archive on the occupancy service', 'success', 'file-earmark-check');
  }

  /**
   * The box's own archive, read or fresh. A string is the sentence to show where
   * there is none to open. Null where it will not load.
   */
  private async _loadBox(
    found: FoundService
  ): Promise<{ archive: R49Archive; files: ServiceFiles; saved: boolean } | string | null> {
    if (found.kind === 'no-railroad') return NO_RAILROAD_MESSAGE;
    if (found.kind === 'no-archive') return await this._loadFresh(found.railroad ?? '');
    // The `ETag` is read before the archive loads. A save that lands between the
    // two then makes the service refuse this page's first save, which would
    // otherwise overwrite it.
    const files = new ServiceFiles(LIVE_BASE, readEtag(found.manifest));
    const archive = await this._loadServiceArchive(files);
    return archive && { archive, files, saved: true };
  }

  private get _boxOpen(): boolean {
    return this._session !== null && this._corpusOpen === null;
  }

  /** Makes `asked` the request shown. False where a later one is. */
  private _claim(asked: number): boolean {
    if (asked < this._shown) return false;
    this._shown = asked;
    return true;
  }

  /**
   * Reads the copy of the corpus again, then counts its findings and makes its
   * statistics. A copy that will not read is left as it was.
   */
  private async _refreshCorpus() {
    let corpus: Corpus | null;
    try {
      corpus = await readCorpus();
    } catch (err) {
      console.error('Failed to read the copy of the corpus', err);
      return;
    }
    this._corpus = corpus;
    this._corpusRows = null;
    this._statistics = null;
    if (corpus === null) return;
    const files = this._findings?.files ?? NO_FINDINGS_FILES;
    const statistics = loadStatistics(LIVE_BASE, corpus.archives, files).then(
      table => (this._statistics = table),
      err => {
        console.error('Failed to read the statistics of the copy of the corpus', err);
        this._statistics = undefined;
      }
    );
    this._corpusRows = await countFindings(LIVE_BASE, corpus.archives, files);
    if (this._picked) await this._countPicked(this._picked);
    await statistics;
  }

  /**
   * Picks a statistics row and opens the archive with the most of its findings.
   * The row picked again clears the pick.
   */
  private async _pickRow(row: CountRow) {
    if (this._picked?.key === row.key) {
      this._clearRow();
      return;
    }
    this._picked = row;
    const asked = ++this._asked;
    const rows = await this._countPicked(row);
    const most = rows?.[0];
    if (this._picked !== row || !most?.findings) return;
    if (most.path === this._corpusOpen) {
      // Open already. The claim keeps an earlier request from replacing it.
      this._claim(asked);
      return;
    }
    await this._openCorpus(most.path, asked);
  }

  /** Shows the counts only while `row` is still picked. */
  private async _countPicked(row: CountRow): Promise<CorpusRow[] | null> {
    if (!this._corpus) return null;
    this._pickedRows = null;
    const files = this._findings?.files ?? NO_FINDINGS_FILES;
    const rows = await countFindings(LIVE_BASE, this._corpus.archives, files, row.filter);
    if (this._picked === row) this._pickedRows = rows;
    return rows;
  }

  private _clearRow() {
    this._picked = null;
    this._pickedRows = null;
  }

  /**
   * Saves the archive open and returns whether it may be left: false, with a
   * toast, while an edit is not saved, and false while the page is about to
   * reload.
   */
  private async _leave(): Promise<boolean> {
    if (this._reloading) return false;
    const save = this._serviceSave;
    if (!save) return true;
    const left = await save.leave();
    // Another archive opened during the save, and is now the one to leave.
    if (save !== this._serviceSave) return await this._leave();
    if (left) return true;
    if (!this._reloading) this._notify(UNSAVED_MESSAGE, 'warning', 'exclamation-triangle', Infinity);
    return false;
  }

  /**
   * Opens the corpus archive at `path`, unless a later request is shown or the
   * page has gone to Live. With `asked` null it reads the archive open again,
   * unless another is open by then. What is open is saved before the load and
   * again after it, since it can be edited meanwhile.
   */
  private async _openCorpus(path: string, asked: number | null = ++this._asked) {
    const dropped = () =>
      this._viewMode === 'live' || (asked === null ? this._corpusOpen !== path : asked < this._shown);
    if (!(await this._leave())) return;
    try {
      let session, moves, loaded;
      // An archive edited while it is read again is read once more, even where the
      // edit was undone.
      do {
        session = this._session;
        moves = session?.history.moves;
        loaded = await openCorpusArchive(LIVE_BASE, path);
        if (dropped() || !(await this._leave()) || dropped()) return;
      } while (this._corpusOpen === path && (this._session !== session || session?.history.moves !== moves));
      if (asked !== null) this._claim(asked);
      this._open(loaded.archive, { files: loaded.files, corpus: path });
    } catch (err) {
      console.error(`Failed to open ${path} from the copy of the corpus`, err);
      this._notify(`Load failed: ${String(err)}`, 'danger', 'exclamation-octagon');
    }
  }

  /** Opens the box's own archive. The corpus archive stays open until it has loaded. */
  private async _backToBox() {
    const asked = ++this._asked;
    if (!(await this._leave())) return;
    const found = await findService();
    if (found === null) {
      this._notify('The occupancy service did not answer, so its archive was not opened.', 'danger', 'exclamation-octagon');
      return;
    }
    await this._openBox(found, asked);
  }

  /**
   * Asks the service to bring its copy of the corpus to `main`. A corpus archive
   * open is then read again, since `main` may have changed its files.
   */
  private async _bringToMain() {
    if (this._bringing) return;
    this._bringing = true;
    try {
      if (!(await this._leave())) return;
      const outcome = await bringToMain();
      if (outcome.kind === 'unsent') {
        this._unsent = [...outcome.files];
        return;
      }
      if (outcome.kind === 'failed') {
        this._notify(outcome.message, 'danger', 'exclamation-diamond', Infinity);
        return;
      }
      this._unsent = null;
      if (this._corpus) this._corpus = { ...this._corpus, commit: outcome.commit };
      if (this._corpusOpen) await this._openCorpus(this._corpusOpen, null);
      await this._refreshCorpus();
    } finally {
      this._bringing = false;
    }
  }

  /** Null, with a toast, where it will not load. */
  private async _loadServiceArchive(files: ServiceFiles): Promise<R49Archive | null> {
    try {
      return await R49Archive.load(files);
    } catch (err) {
      console.error('Failed to load the archive on the occupancy service', err);
      this._notify(`Load failed: ${String(err)}`, 'danger', 'exclamation-octagon');
      return null;
    }
  }

  /**
   * A fresh archive named `name`, which the first save creates on the service, or
   * the sentence to show where the camera sends no picture.
   */
  private async _loadFresh(name: string) {
    const frame = await this._camera!.next();
    // The watch reports only a change, and this read already set `ready`.
    this._cameraReady = this._camera!.ready;
    const bytes = frame && new Uint8Array(await frame.bytes.arrayBuffer());
    const size = bytes && (await imageSize(bytes));
    if (!bytes || !size) return NO_FRAME_MESSAGE;
    const files = new ServiceFiles(LIVE_BASE, null, { creating: true });
    return { archive: await freshArchive(files, name, bytes, size), files, saved: false };
  }

  disconnectedCallback() {
    window.removeEventListener('keydown', this._onKeyDown);
    window.removeEventListener('beforeunload', this._onBeforeUnload);
    document.removeEventListener('visibilitychange', this._onVisibilityChange);
    this._serviceSave?.stop();
    this._camera?.stop();
    this._watching = false;
    super.disconnectedCallback();
  }

  /** Whether the archive takes writes: the service sent an `ETag`, or the first save creates it. */
  private get _writable(): boolean {
    return Boolean(this._files?.etag || this._files?.creating);
  }

  /** Whether editing is off: the service sent no `ETag`. */
  private get _readOnly(): boolean {
    return this._files !== null && this._files.etag === null && !this._files.creating;
  }

  protected willUpdate(changed: PropertyValues) {
    if (changed.has('_viewMode')) {
      this._liveDetails = null;
      this._liveDetailsOpen = false;
      this._liveRefusal = null;
    }
  }

  /** Watches the service's camera only while the camera button is on screen. */
  protected updated() {
    const want =
      this._camera !== null && this._writable && this._viewMode === 'label' && this._corpusOpen === null;
    if (want === this._watching) return;
    this._watching = want;
    if (want) this._camera!.watch(() => (this._cameraReady = this._camera!.ready));
    else this._camera!.stop();
  }

  private _onVisibilityChange = () => {
    if (document.visibilityState === 'hidden') void this._serviceSave?.saveNow();
  };

  private _reload() {
    location.reload();
  }

  /** Asks before the tab closes or reloads while an edit has not reached the service. */
  private _onBeforeUnload = (event: BeforeUnloadEvent) => {
    if (this._reloading || !this._session?.history.isDirty) return;
    event.preventDefault();
    // Some engines read only this legacy property, and ask only where it is not
    // empty.
    event.returnValue = true;
  };

  /**
   * Undo, redo and save, in the views that show the editor, with an archive open.
   * Cmd/Ctrl+S works in a field too, and cancels the browser's Save Page even
   * where it saves nothing.
   */
  private _onKeyDown = async (event: KeyboardEvent) => {
    if (this._viewMode === 'live' || !this._session) return;
    if (!event.metaKey && !event.ctrlKey) return;

    const key = event.key.toLowerCase();
    if (key === 's') {
      event.preventDefault();
      if (event.repeat || isInsideOpenDialog(event)) return;
      await this._serviceSave?.saveNow();
      return;
    }
    if (isTypingTarget(event)) return;

    if (key === 'z' && !event.shiftKey) {
      event.preventDefault();
      await this._undo();
    } else if ((key === 'z' && event.shiftKey) || key === 'y') {
      event.preventDefault();
      await this._redo();
    }
  };

  private async _undo() {
    await this._session?.undo();
  }

  private async _redo() {
    await this._session?.redo();
  }

  /**
   * Replaces the session, its files and its saves. `corpus` is the path of a
   * corpus archive, or null for the box's own.
   */
  private _open(
    archive: R49Archive,
    {
      files = null,
      saved = true,
      newArchive = false,
      corpus = null,
    }: { files?: ServiceFiles | null; saved?: boolean; newArchive?: boolean; corpus?: string | null } = {}
  ) {
    const session = new EditSession(archive, { saved, newArchive, corpus: corpus !== null });
    if (this._viewMode !== 'live') session.setView(this._viewMode);
    this._session = session;
    this._files = files;
    this._corpusOpen = corpus;
    this._emptyMessage = null;
    this._serviceSave?.stop();
    this._serviceSave =
      files && !this._reloading
        ? new ServiceSave(session, files, outcome => this._onSave(session, outcome), () => this._settingsDialog.open)
        : null;
    session.subscribe(() => {
      // An undo or a redo can move the session to another view.
      if (this._session === session && this._viewMode !== 'live') this._viewMode = session.view;
      this.requestUpdate();
    });
  }

  /** Leaves no archive open, and the editor says `message`. */
  private _close(message: string) {
    this._serviceSave?.stop();
    this._serviceSave = null;
    this._session = null;
    this._files = null;
    this._corpusOpen = null;
    this._emptyMessage = message;
  }

  /** Says nothing of a save that landed, or of one whose `session` is closed. */
  private _onSave(session: EditSession, outcome: SaveOutcome) {
    if (session !== this._session) return;
    switch (outcome.kind) {
      case 'saved':
        this.requestUpdate();
        return;
      case 'stale':
        this._stale(outcome.creating ? CREATED_ELSEWHERE_MESSAGE : STALE_MESSAGE);
        return;
      case 'refused':
        this._notify(outcome.message, 'danger', 'exclamation-diamond', Infinity);
        return;
      case 'failed':
        console.error('Failed to save archive', outcome.error);
        this._notify(`Save failed: ${String(outcome.error)}`, 'danger', 'exclamation-diamond');
    }
  }

  /** Says `message`, stops saving and reloads the page, which loses what was not saved. */
  private _stale(message: string) {
    this._reloading = true;
    this._serviceSave?.stop();
    this._notify(message, 'danger', 'exclamation-diamond', Infinity);
    setTimeout(() => this._reload(), RELOAD_MS);
  }

  private async _onFrameCapture() {
    const camera = this._camera;
    if (!camera || this._addingFrame) return;
    this._addingFrame = true;
    let frame;
    try {
      frame = await camera.next();
    } finally {
      this._addingFrame = false;
    }
    this._cameraReady = camera.ready;
    if (frame === null) {
      this._notify(
        'No new picture from the occupancy service\'s camera, so nothing was added.',
        'warning',
        'exclamation-triangle',
        Infinity
      );
      return;
    }
    await this._addFrame(frame.bytes);
  }

  /**
   * Adds a frame from the service to the archive, in the reference image's pose
   * and by the editor's own rules (`imageAdd.ts`). Toasts the file's name, or why
   * nothing was added.
   */
  private async _addFrame(bytes: Blob) {
    if (this._addingFrame) return;
    const session = this._session;
    if (!session) {
      this._notify(
        'No layout is open, so the frame was not added.',
        'warning',
        'exclamation-triangle',
        Infinity
      );
      return;
    }
    if (this._refuseReadOnly()) return;
    this._addingFrame = true;
    try {
      const aligned = await alignFrame(bytes);
      if (aligned.kind === 'refused') {
        this._notify(aligned.message, 'warning', 'exclamation-triangle', Infinity);
        return;
      }
      const filename = captureFilename();
      const refusal = await addPrepared(session, filename, filename, aligned.bytes);
      if (refusal) {
        this._notify(refusal, 'warning', 'exclamation-triangle', Infinity);
        return;
      }
      this._notify(`Added ${filename}`, 'success', 'file-earmark-plus');
    } catch (err) {
      console.error('Failed to add the frame', err);
      this._notify(`Add failed: ${String(err)}`, 'danger', 'exclamation-octagon');
    } finally {
      this._addingFrame = false;
    }
  }

  private _onViewChange(e: CustomEvent<LookViewDetail>) {
    this._viewMode = e.detail.name as ViewMode;
    this._viewChosen = true;
    if (this._viewMode !== 'live') this._session?.setView(this._viewMode);
    const saved = this._serviceSave?.saveNow() ?? Promise.resolve();
    if (this._viewMode === 'review') void saved.then(() => this._refreshCorpus());
  }

  /** Live shows the box's archive, so the service must have one and no corpus archive be open. */
  private get _liveOffered(): boolean {
    if (this._corpusOpen !== null) return false;
    return this._boxArchive || (this._files !== null && !this._files.creating);
  }

  private get _views() {
    return VIEW_MODES.filter(
      ({ mode }) => (mode !== 'review' || this._findings?.served) && (mode !== 'live' || this._liveOffered)
    );
  }

  /**
   * Saves first, so that the new image keeps the sensors and the layout on
   * screen, then asks. Where the save did not land, its toast says why.
   */
  private async _askReference() {
    const session = this._session;
    if (!session || this._addingFrame) return;
    await this._serviceSave?.saveNow();
    if (session.history.isDirty || this._reloading) return;
    const count = session.archive.getImages().filter(image => image.filename.startsWith('images/')).length;
    await this._referenceDialog.show(count);
  }

  /**
   * Sends the camera's next picture to the service as the new reference image,
   * with the layout under a new id. Once the service has taken it, closes the
   * old archive and loads the new one, which opens unless a later request is
   * shown by then.
   */
  private async _takeReference() {
    const session = this._session;
    const files = this._files;
    const camera = this._camera;
    if (!session || !files || !camera || this._addingFrame) return;
    const asked = ++this._asked;
    this._addingFrame = true;
    try {
      const frame = await camera.next();
      this._cameraReady = camera.ready;
      const bytes = frame && new Uint8Array(await frame.bytes.arrayBuffer());
      const size = bytes && (await imageSize(bytes));
      if (!bytes || !size) {
        this._notify(
          "No picture from the occupancy service's camera, so the reference image was not changed.",
          'warning',
          'exclamation-triangle',
          Infinity
        );
        return;
      }
      const old = session.archive.getManifest();
      const manifest: ManifestData = {
        ...structuredClone(old),
        id: make_id(),
        camera: { ...old.camera, resolution: size },
        reference: captureFilename(),
      };
      // Not `files`: a save of the old archive still running would go on with the new `ETag`.
      const newFiles = new ServiceFiles(files.base, files.etag);
      const outcome = await postReference(newFiles, manifest, bytes);
      if (outcome.kind === 'stale') {
        this._stale(STALE_MESSAGE);
        return;
      }
      if (outcome.kind === 'refused') {
        this._notify(outcome.message, 'danger', 'exclamation-diamond', Infinity);
        return;
      }
      this._boxArchive = true;
      if (this._session !== session) return;
      this._claim(asked);
      this._close(REFERENCE_LOADING_MESSAGE);
      const archive = await this._loadServiceArchive(newFiles);
      if (asked < this._shown) return;
      if (archive === null) {
        this._close(REFERENCE_FAILED_MESSAGE);
        return;
      }
      this._open(archive, { files: newFiles, newArchive: true });
    } catch (err) {
      console.error('Failed to take a new reference image', err);
      this._notify(`New reference image failed: ${String(err)}`, 'danger', 'exclamation-diamond');
    } finally {
      this._addingFrame = false;
    }
  }

  private async _onLayoutChange(e: CustomEvent<{ layout: LayoutSettings }>) {
    if (this._refuseReadOnly()) return;
    await this._session?.editLayout(e.detail.layout);
  }

  private async _onCameraHeightChange(e: CustomEvent<{ camera_height_mm: number | undefined }>) {
    if (this._refuseReadOnly()) return;
    await this._session?.setCameraHeight(e.detail.camera_height_mm);
  }

  /** Returns whether the service is read-only, and says so where it is. */
  private _refuseReadOnly(): boolean {
    if (!this._readOnly) return false;
    this._notify(READ_ONLY_MESSAGE, 'warning', 'exclamation-triangle', Infinity);
    return true;
  }

  /** Adds the view and the image where they are not those on screen: "Undo delete car — Label, img_3.jpg". */
  private _qualified(verb: string, label: string | null, entry: HistoryEntry | null): string {
    const session = this._session;
    if (!label || !session) return verb;
    const view = revealView(entry, session.view);
    const image = revealTarget(entry);
    const where = [
      view === session.view ? null : VIEW_MODES.find(({ mode }) => mode === view)!.label,
      image && image !== session.image?.filename ? image : null,
    ].filter(part => part !== null);
    return where.length ? `${verb} ${label} — ${where.join(', ')}` : `${verb} ${label}`;
  }

  private _renderBand(manifest: ManifestData | null) {
    const layout = manifest?.layout ?? null;
    const where = this._corpusOpen === null ? 'occupancy service' : `corpus ${this._corpusOpen}`;
    return html`<look-band ui="occupancy">
      ${layout
        ? html`<look-about name=${layout.name ?? ''} detail=${layout.scale}></look-about>`
        : nothing}
      ${manifest ? this._renderDpt(this._check(manifest).fit) : nothing}
      ${this._writable ? html`<look-reading>${where}</look-reading>` : nothing}
      ${this._renderDelay()}
      <look-gear @look-press=${() => this._settingsDialog.show()}></look-gear>
    </look-band>`;
  }

  private _renderDelay() {
    const delays = this._liveDetails?.delays;
    if (delays === undefined) return nothing;
    const ms = (value: number) => `${value.toFixed(0)} ms`;
    const label =
      `Service delay: median ${ms(delays.median_ms)}, max ${ms(delays.max_ms)}, ` +
      `mean ${ms(delays.mean_ms)}, since ${localTime(delays.since)}`;
    return html`<look-reading label=${label}
      >Service delay ${delays.median_ms.toFixed(0)} / ${ms(delays.max_ms)}</look-reading
    >`;
  }

  /** `residual` is null until the fit is over-determined, and the tooltip is then empty. */
  private _renderDpt({ dpt, residual }: CalibrationFit) {
    if (dpt === null) {
      return html`<look-reading
        label="Click the image to place calibration points. Two points at the same height and different positions resolve DPT."
        >Not calibrated</look-reading
      >`;
    }
    const fit = residual === null ? '' : `fit residual ${residual.toFixed(1)} px`;
    return html`<look-reading label=${fit}>DPT ${dpt.toFixed(1)}</look-reading>`;
  }

  private _check(manifest: ManifestData) {
    if (this._checked?.layout !== manifest.layout) {
      this._checked = {
        layout: manifest.layout,
        fit: calibrationFit(manifest),
        missing: missingLayoutMetadata(manifest),
      };
    }
    return this._checked;
  }

  private _renderRail() {
    return html`<look-rail @look-view=${this._onViewChange}>
      ${this._views.map(
        ({ mode, icon, label }) => html`<look-view
          name=${mode}
          icon=${icon}
          label=${label}
          ?current=${this._viewMode === mode}
        ></look-view>`
      )}
      ${this._viewMode === 'live' ? this._renderLiveRail() : this._renderEditorGroups()}
    </look-rail>`;
  }

  private _renderEditorGroups() {
    const session = this._session;
    const editable = !this._readOnly;
    return html`
      ${editable ? this._renderHistory() : nothing}
      ${session && editable
        ? html`<look-group label="Tools">
            ${session.tools.map(spec => {
              const disabled = spec.needsDpt && !session.calibrated;
              return html`<look-command
                id="tool-${spec.tool}"
                icon=${spec.icon}
                label=${spec.label}
                ?pressed=${spec.tool === session.tool}
                ?disabled=${disabled}
                reason=${disabled ? GATE_REASON : ''}
                @look-press=${() => session.selectTool(spec.tool)}
              ></look-command>`;
            })}
          </look-group>
          ${this._viewMode === 'setup' && this._files?.etag && this._corpusOpen === null
            ? this._renderReference()
            : nothing}`
        : nothing}
      ${this._renderCorpusGroup()}
    `;
  }

  private _renderCorpusGroup() {
    const review = this._viewMode === 'review';
    if (!review && this._corpusOpen === null) return nothing;
    return html`<look-group label="Corpus">
      ${review
        ? html`<look-command
            id="corpus-main"
            icon="arrow-repeat"
            label="Bring the Copy to main"
            ?disabled=${this._bringing}
            @look-press=${() => void this._bringToMain()}
          ></look-command>`
        : nothing}
      ${this._corpusOpen === null
        ? nothing
        : html`<look-command
            id="corpus-back"
            icon="box-arrow-left"
            label="Back to the Box's Archive"
            @look-press=${() => void this._backToBox()}
          ></look-command>`}
    </look-group>`;
  }

  private _renderLiveRail() {
    if (this._service === null) return nothing;
    return html`<rr-live-rail
      .details=${this._liveDetails}
      .detailsOpen=${this._liveDetailsOpen}
      @rr-details-toggle=${(e: CustomEvent<DetailsToggleDetail>) => (this._liveDetailsOpen = e.detail.open)}
      @rr-refusal-change=${(e: CustomEvent<RefusalChangeDetail>) => (this._liveRefusal = e.detail.refusal)}
    ></rr-live-rail>`;
  }

  private _renderReference() {
    return html`<look-group label="Reference">
      <look-command
        id="reference-take"
        icon="camera"
        label="New Reference Image"
        @look-press=${() => void this._askReference()}
      ></look-command>
    </look-group>`;
  }

  private _renderHistory() {
    const session = this._session;
    return html`
      <look-group label="History">
        <look-command
          id="edit-undo"
          icon="arrow-counterclockwise"
          label=${this._qualified('Undo', session?.history.undoLabel ?? null, session?.history.undoEntry ?? null)}
          key="Mod+Z"
          ?disabled=${!session?.history.canUndo}
          @look-press=${this._undo}
        ></look-command>
        <look-command
          id="edit-redo"
          icon="arrow-clockwise"
          label=${this._qualified('Redo', session?.history.redoLabel ?? null, session?.history.redoEntry ?? null)}
          key="Shift+Mod+Z"
          ?disabled=${!session?.history.canRedo}
          @look-press=${this._redo}
        ></look-command>
      </look-group>
    `;
  }

  private _renderCorpus() {
    return html`<rr-corpus-list
      .commit=${this._corpus?.commit ?? null}
      .rows=${this._picked ? this._pickedRows : this._corpusRows}
      .modelTags=${this._findings?.modelTags ?? NO_MODEL_TAGS}
      .open=${this._corpusOpen}
      .rowLabel=${this._picked?.label ?? null}
      .unsent=${this._unsent}
      @rr-corpus-open=${(e: CustomEvent<CorpusOpenDetail>) => void this._openCorpus(e.detail.path)}
    >
      ${this._statistics === undefined
        ? nothing
        : html`<rr-statistics-table
            .table=${this._statistics}
            .picked=${this._picked?.key ?? null}
            @rr-statistics-pick=${(e: CustomEvent<StatisticsPickDetail>) => void this._pickRow(e.detail.row)}
          ></rr-statistics-table>`}
    </rr-corpus-list>`;
  }

  render() {
    let manifest: ManifestData | null = null;
    try {
      if (this._session) manifest = this._session.archive.getManifest();
    } catch (e) {
      // Not reached: `EditSession` reads the manifest when it is made.
    }
    const layout: Layout | null = manifest?.layout ?? null;

    if (this._noService) {
      return html`<look-shell>
        <look-band ui="occupancy"></look-band>
        <main><div class="no-service">${NO_SERVICE_MESSAGE}</div></main>
      </look-shell>`;
    }

    const review = this._viewMode === 'review';
    return html`
      <look-shell>
        ${this._renderBand(manifest)} ${this._renderRail()}
        <main>
          ${this._viewMode !== 'live'
            ? html`
                <rr-editor-view
                  .session=${this._session}
                  .cameraReady=${this._cameraReady}
                  .capturable=${this._corpusOpen === null}
                  .readOnly=${this._readOnly}
                  .emptyMessage=${this._emptyMessage}
                  .findingsFiles=${review ? (this._findings?.files ?? NO_FINDINGS_FILES) : NO_FINDINGS_FILES}
                  .findingsRefusal=${review ? (this._findings?.refusal ?? null) : null}
                  .findingsRow=${review ? this._picked : null}
                  @rr-findings-clear=${() => this._clearRow()}
                  @rr-notify=${this._onNotify}
                  @rr-frame-capture=${this._onFrameCapture}
                ></rr-editor-view>
                ${review ? this._renderCorpus() : nothing}`
            // Removed and not hidden, which closes its connection to the service.
            : html`<rr-live-view
                .sources=${this._service}
                .detailsOpen=${this._liveDetailsOpen}
                .refusal=${this._liveRefusal}
                @rr-details-change=${(e: CustomEvent<DetailsChangeDetail>) => (this._liveDetails = e.detail.details)}
              ></rr-live-view>`}
        </main>
      </look-shell>

      <!-- The placeholder layout is for the dialog to render against, not an
           answer any archive gave. -->
      <rr-reference-dialog @rr-reference-confirm=${() => void this._takeReference()}></rr-reference-dialog>
      <rr-settings-dialog
        .layout=${layout ?? { name: '', scale: 'N', calibration: { points: [] } }}
        .requiredMissing=${manifest ? this._check(manifest).missing : []}
        @rr-layout-change=${this._onLayoutChange}
        @rr-camera-height-change=${this._onCameraHeightChange}
        @rr-settings-close=${() => void this._serviceSave?.saveNow()}
      ></rr-settings-dialog>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'rr-app': RRApp;
  }
}
