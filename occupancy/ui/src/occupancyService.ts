/**
 * An occupancy service as the live view's source (`docs/UI.md` § An occupancy
 * service is found at `/live` and read in one place). `next()` and `resultFor`
 * never reject: a request that fails becomes an answer in which every sensor
 * reads `unknown`.
 */

import { R49Archive, getDPT, memoryFiles } from '@rails49/r49';
import type { ManifestData, Sensor } from '@rails49/r49';
import type {
  FrameResult,
  FrameSource,
  ResultSource,
  ServiceDetails,
  SourceFrame,
  SourceLayout,
} from './liveSources.js';
import type { SensorState } from './occupancy.js';
import {
  LATEST_TIMEOUT_MS,
  LIVE_BASE,
  errorText,
  eventsUrl,
  latestUrl,
  SENSORS_NAME,
  archiveFileUrl,
  manifestUrl,
  readLatest,
} from './liveContract.js';
import type { LiveAnswer, LiveDetails, LivePayload, LiveSensorState } from './liveContract.js';

/** The pause before asking again after a failed `latest`. */
const FAILED_RETRY_MS = 1000;

/**
 * The pause before reopening an `events` connection that closed for good.
 * `EventSource` retries a dropped connection itself, but not one that got a
 * non-200 answer.
 */
const EVENTS_RETRY_MS = 5000;

/** `EventSource.CLOSED`, which a test's fake may lack. */
const EVENTSOURCE_CLOSED = 2;

const NO_PICTURE = 'No picture from the camera';

const NO_SERVICE = 'Cannot reach the occupancy service';

/**
 * The service at `base`, on this origin. One object is both sources, since the
 * service answers a frame and that frame's L1 together.
 */
export function occupancyService(base: string = LIVE_BASE): FrameSource & ResultSource {
  /** Between `start()` or `open()` and `stop()` or `close()`. */
  let running = false;
  /** The service's own, or null until a manifest validates. */
  let layout: SourceLayout | null = null;
  /** The `frame_id` of the last frame decoded, sent back as `after`. */
  let lastId: string | null = null;
  /** The object URL on screen, released when the next frame has decoded. */
  let shown: string | null = null;
  /** Whether to ask for patches. */
  let patches = false;
  /** The last answer's, released with the next answer. */
  let patchUrls: string[] = [];
  /** The last frame decoded, given again on a turn with no new one. */
  let picture: SourceFrame | null = null;
  /** The answers that came with the turn `next()` just gave. */
  let pending: FrameResult | null = null;
  /** The `latest` request, which leaving the view aborts. */
  let inFlight: AbortController | null = null;
  /** In ms, before the next ask. Set after a failure. */
  let pause = 0;
  let events: EventSource | null = null;
  let reopening: ReturnType<typeof setTimeout> | null = null;
  /** How many times `events` has connected in this session. */
  let connects = 0;

  const sleep = (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms));

  function release(url: string | null) {
    if (url !== null) URL.revokeObjectURL(url);
  }

  function releasePatches() {
    for (const url of patchUrls) URL.revokeObjectURL(url);
    patchUrls = [];
  }

  /** Makes object URLs of the patches, and releases the last answer's. */
  function detailsOf(live: LiveDetails): ServiceDetails {
    releasePatches();
    const { patches: parts, ...fields } = live;
    if (parts === undefined) return fields;
    const urls = new Map<string, string>();
    for (const [id, blob] of parts) {
      const url = URL.createObjectURL(blob);
      patchUrls.push(url);
      urls.set(id, url);
    }
    return { ...fields, patches: urls };
  }

  /** Reads the service's manifest and sensors into `layout`. A 404 for the sensors file is no sensors. */
  async function readManifest(): Promise<void> {
    const response = await fetch(manifestUrl(base));
    if (!response.ok) throw new Error(`the manifest answered ${response.status}`);
    const archive = new R49Archive(memoryFiles());
    archive.setManifest((await response.json()) as ManifestData);
    const sensors = await fetch(archiveFileUrl(base, SENSORS_NAME));
    if (sensors.ok) archive.setSensors(((await sensors.json()) as { sensors: Sensor[] }).sensors);
    else if (sensors.status !== 404) throw new Error(`the sensors file answered ${sensors.status}`);
    const manifest = archive.getManifest();
    layout = {
      sensors: archive.getSensors(),
      resolution: manifest.camera.resolution,
      dpt: getDPT(manifest),
      tracks: manifest.layout.tracks ?? [],
      calibrationPoints: manifest.layout.calibration.points,
    };
  }

  /** One `latest` answer, or why there is none. */
  async function ask(): Promise<{ answer: LiveAnswer } | { failed: string }> {
    const controller = new AbortController();
    inFlight = controller;
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, LATEST_TIMEOUT_MS);
    try {
      const response = await fetch(latestUrl(base, lastId, patches), { signal: controller.signal });
      return { answer: await readLatest(response) };
    } catch (err) {
      if (timedOut) return { failed: `no answer in ${LATEST_TIMEOUT_MS / 1000} s` };
      if (!running) return { failed: 'the view was left' };
      return { failed: errorText(err) };
    } finally {
      clearTimeout(timer);
      if (inFlight === controller) inFlight = null;
    }
  }

  /** Makes `blob` the picture on screen. `next()` waits for this, so a slow device holds the loop. */
  async function decode(blob: Blob): Promise<SourceFrame> {
    const url = URL.createObjectURL(blob);
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      // `shutdown()` did not know this URL. The catch below releases it.
      if (!running) throw new Error('the view was left while a frame was decoding');
      release(shown);
      shown = url;
      picture = {
        source: image,
        width: image.naturalWidth,
        height: image.naturalHeight,
        src: url,
      };
      return picture;
    } catch (err) {
      release(url);
      throw err;
    }
  }

  /** The picture on screen, or an empty image before the first, marked not fresh. */
  function samePicture(): SourceFrame {
    if (picture !== null) {
      return { source: picture.source, width: picture.width, height: picture.height, fresh: false };
    }
    return { source: new Image(), width: 0, height: 0, fresh: false };
  }

  function unreachable(): FrameResult {
    const states = new Map<string, SensorState>();
    for (const sensor of layout?.sensors ?? []) {
      states.set(sensor.id, { state: 'unknown', reason: 'no-service' });
    }
    return { sensorStates: states, notice: NO_SERVICE };
  }

  /** Logs a failed turn and answers it. The next ask comes after a pause. */
  function failed(detail: string): SourceFrame {
    console.error(`Cannot read the occupancy service at ${base}: ${detail}`);
    pause = FAILED_RETRY_MS;
    releasePatches();
    pending = unreachable();
    return samePicture();
  }

  function stateOf(entry: LiveSensorState): SensorState {
    switch (entry.state) {
      case 'occupied':
        // No `detection`: the boxes in `l0` may belong to an earlier frame.
        return { state: 'occupied', confidence: entry.confidence };
      case 'clear':
        return { state: 'clear' };
      case 'unknown':
        return { state: 'unknown', serviceReason: entry.reason };
    }
  }

  /**
   * L0 and L1, keyed on the held layout. A sensor the service did not report is
   * `not-reported`, and one the layout lacks is left out.
   */
  function answersFor(payload: LivePayload): FrameResult {
    const states = new Map<string, SensorState>();
    for (const sensor of layout?.sensors ?? []) {
      const entry = payload.l1[sensor.id];
      states.set(sensor.id, entry ? stateOf(entry) : { state: 'unknown', reason: 'not-reported' });
    }

    const l0 = payload.l0;
    if (l0 === undefined) {
      return { sensorStates: states };
    }
    return { detections: l0.detections, sensorStates: states };
  }

  /**
   * Holds one connection to `events` and reads no message from it: L1 on screen
   * comes only from `latest`. A reconnect re-reads the manifest, since the
   * service drops every event client after a save.
   */
  function connect() {
    if (!running || events !== null) return;
    const stream = new EventSource(eventsUrl(base));
    events = stream;
    stream.onopen = () => {
      connects++;
      // The first connect follows the read in `open()`, and reads again only
      // where no layout is held.
      if (connects > 1 || layout === null) void refresh();
    };
    stream.onerror = () => {
      if (stream.readyState !== EVENTSOURCE_CLOSED) return;
      stream.close();
      if (events === stream) events = null;
      if (!running) return;
      reopening = setTimeout(() => {
        reopening = null;
        connect();
      }, EVENTS_RETRY_MS);
    };
  }

  /** Keeps the held layout where the read fails. */
  async function refresh() {
    try {
      await readManifest();
    } catch (err) {
      console.error('Failed to re-read the occupancy service manifest', err);
    }
  }

  /** Safe to call twice, and without an `open()`. The layout stays held. */
  function shutdown() {
    running = false;
    inFlight?.abort();
    inFlight = null;
    if (reopening !== null) clearTimeout(reopening);
    reopening = null;
    events?.close();
    events = null;
    release(shown);
    shown = null;
    releasePatches();
    picture = null;
    pending = null;
    pause = 0;
  }

  return {
    get layout() {
      return layout;
    },

    async start() {
      running = true;
    },

    async open() {
      running = true;
      connects = 0;
      let error: string | null = null;
      try {
        await readManifest();
      } catch (err) {
        console.error(`Failed to read the occupancy service manifest at ${base}`, err);
        error = errorText(err);
      }
      connect();
      return error;
    },

    stop() {
      shutdown();
    },

    setPatches(on: boolean) {
      patches = on;
    },

    close() {
      shutdown();
    },

    async next(): Promise<SourceFrame | null> {
      while (running) {
        if (pause > 0) {
          const waited = pause;
          pause = 0;
          await sleep(waited);
          if (!running) return null;
        }

        const result = await ask();
        if (!running) return null;
        if ('failed' in result) return failed(result.failed);

        const { payload, frame, details } = result.answer;

        if (frame === null) {
          // `LIVE.md` has the service wait about 1 s before this answer, which
          // paces the loop.
          pending = {
            sensorStates: answersFor(payload).sensorStates,
            notice: NO_PICTURE,
            details: detailsOf(details),
          };
          return samePicture();
        }

        // New when the id differs, not when it is greater: a restarted service
        // numbers from scratch. On a repeated id, `after` held the request for
        // about 1 s, so ask again.
        if (payload.frame_id === lastId) continue;

        let decoded: SourceFrame;
        try {
          decoded = await decode(frame);
        } catch (err) {
          if (!running) return null;
          return failed(`the frame did not decode: ${errorText(err)}`);
        }

        lastId = payload.frame_id;
        pending = { ...answersFor(payload), details: detailsOf(details) };
        return decoded;
      }
      return null;
    },

    async resultFor(): Promise<FrameResult> {
      return pending ?? unreachable();
    },
  };
}
