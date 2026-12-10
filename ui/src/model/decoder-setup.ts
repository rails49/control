/**
 * The setup row and the makes row as the page reads them, a decoder's status,
 * and the words the stock view shows for them
 * ([rails49/.github#116](https://github.com/rails49/.github/issues/116),
 * BUS.md `tc49/curves/state/setup/<addr>` and `tc49/curves/state/makes`).
 * The names follow `tc49.lib.decoder_setup`. No DOM.
 */

import { CV_MAX, VALUE_MAX } from "./cv.js";
import { kmhOf, wholeKmh } from "./curve.js";
import type { Scale } from "./settings.js";
import type { DecoderDoc } from "./store.js";
import type { DecoderAction, TraceEvent } from "./trace.js";

/** How an action on a decoder stands. */
export type SetupState = "running" | "done" | "failed";

/** A CV whose value read off the decoder is not the one in its record. */
export interface Difference {
  cv: number;
  record: number;
  read: number;
}

/** One setup row, read: `detail` `null` where the row has none, `differs`
 *  `null` where it has none and empty where a read found no CV different. */
export interface SetupRow {
  addr: string;
  action: DecoderAction;
  state: SetupState;
  detail: string | null;
  differs: readonly Difference[] | null;
}

/** A CV write refused for a decoder of a make: every write of `cv` where
 *  `value` is `null`, else a write of that value. */
export interface NeverWrite {
  cv: number;
  value: number | null;
}

/** One make the makes row lists: `make` is the name a record and
 *  `decoder_wanted` give it by, `name` the one a person reads. */
export interface ListedMake {
  make: string;
  name: string;
  never: readonly NeverWrite[];
}

const ACTIONS: ReadonlySet<unknown> = new Set(["setup", "adjust", "read"]);
const STATES: ReadonlySet<unknown> = new Set(["running", "done", "failed"]);

/** Whether `value` is a whole number from `low` to `high`. */
function whole(value: unknown, low: number, high: number): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= low && value <= high;
}

/** Whether `value` is a non-empty string. */
function named(value: unknown): value is string {
  return typeof value === "string" && value !== "";
}

/** Whether `value` is a JSON object, not a list. */
function object(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** One `differs` entry read, `null` where it does not read. */
function difference(entry: unknown): Difference | null {
  if (!object(entry)) return null;
  const { cv, record, read } = entry;
  if (!whole(cv, 1, CV_MAX) || !whole(record, 0, VALUE_MAX) || !whole(read, 0, VALUE_MAX)) {
    return null;
  }
  return { cv, record, read };
}

/**
 * A `setup` event read, `null` where it does not read as BUS.md states it.
 * `addr` is a non-empty string, `action` one of `setup`, `adjust` and
 * `read`, and `state` one of `running`, `done` and `failed`. `detail` absent
 * reads as `null`, and present is a string. `differs` absent reads as
 * `null`, and present is a list of `{cv, record, read}`, `cv` a whole number
 * from 1 to 1024 and `record` and `read` from 0 to 255, kept in the order
 * given. A field that is present and `null` is refused. `null` for any other
 * event and for a cleared row.
 *
 * `JSON.parse` reads `5.0` as `5`, so the page takes a whole number written
 * with a fraction where `tc49.lib.decoder_setup` does not.
 */
export function setupRow(event: TraceEvent): SetupRow | null {
  if (event.event !== "setup") return null;
  const { addr, action, state, detail, differs } = event;
  if (!named(addr) || !ACTIONS.has(action) || !STATES.has(state)) return null;
  if (detail !== undefined && typeof detail !== "string") return null;
  let read: Difference[] | null = null;
  if (differs !== undefined) {
    if (!Array.isArray(differs)) return null;
    read = [];
    for (const entry of differs) {
      const one = difference(entry);
      if (one === null) return null;
      read.push(one);
    }
  }
  return {
    addr,
    action: action as DecoderAction,
    state: state as SetupState,
    detail: detail ?? null,
    differs: read,
  };
}

/** The address of a `setup` event that says its row was cleared
 *  (`Live.read`), `null` for any other event. */
export function setupCleared(event: TraceEvent): string | null {
  const { addr } = event;
  if (event.event !== "setup" || event["cleared"] !== true) return null;
  return named(addr) ? addr : null;
}

/** One `never` entry read, `null` where it does not read. */
function neverWrite(entry: unknown): NeverWrite | null {
  if (!object(entry)) return null;
  const { cv, value } = entry;
  if (!whole(cv, 1, CV_MAX)) return null;
  if (value !== undefined && !whole(value, 0, VALUE_MAX)) return null;
  return { cv, value: value ?? null };
}

/** One `makes` entry read, `null` where it does not read. */
function listedMake(entry: unknown): ListedMake | null {
  if (!object(entry)) return null;
  const { make, name, never } = entry;
  if (!named(make) || !named(name) || !Array.isArray(never)) return null;
  const writes: NeverWrite[] = [];
  for (const write of never) {
    const one = neverWrite(write);
    if (one === null) return null;
    writes.push(one);
  }
  return { make, name, never: writes };
}

/**
 * A `makes` event read: each make in the row's order, `null` where the row
 * does not read as BUS.md states it. `makes` is a list, and each entry has
 * `make` and `name` non-empty strings and `never` a list of `{cv}` or
 * `{cv, value}`, `cv` a whole number from 1 to 1024 and `value` from 0 to
 * 255. `value` absent reads as `null`, and present and `null` is refused.
 * One entry that does not read refuses the whole row.
 */
export function listedMakes(event: TraceEvent): readonly ListedMake[] | null {
  if (event.event !== "makes" || !Array.isArray(event["makes"])) return null;
  const makes: ListedMake[] = [];
  for (const entry of event["makes"] as unknown[]) {
    const one = listedMake(entry);
    if (one === null) return null;
    makes.push(one);
  }
  return makes;
}

/** The entry of `make`, `null` where there is no list, no `make` or no such
 *  entry. */
export function listed(
  makes: readonly ListedMake[] | null,
  make: string | undefined,
): ListedMake | null {
  return makes?.find((entry) => entry.make === make) ?? null;
}

/** How a decoder stands: not set by control, set and not measured since, set
 *  and its estimated top speed within the band, or outside it. */
export type DecoderStatus = "not-set" | "not-measured" | "set" | "needs-set";

/** The allowance on each edge of the band, in km/h, that `wholeKmh` makes:
 *  75 km/h in N is 130.20833333333334 mm/s and reads as 75. */
const ALLOWANCE_KMH = 1e-6;

/**
 * The status of the decoder whose record is `record`, `null` where the store
 * has none. `estimated` is the curve row's, in mm/s; `maxSpeed` the car's
 * maximum speed in scale km/h. Not set where the record has no `cvs`. Set,
 * not measured, where there is no estimate or no scale to put it in km/h.
 * Set where the estimate is from 100% to 120% of `maxSpeed`, both edges
 * included; needs a setup otherwise.
 */
export function decoderStatus(
  record: DecoderDoc | null,
  estimated: number | null,
  maxSpeed: number,
  scale: Scale | null,
): DecoderStatus {
  if (record?.cvs === undefined) return "not-set";
  if (estimated === null || scale === null) return "not-measured";
  const kmh = kmhOf(estimated, scale);
  const within = kmh >= maxSpeed - ALLOWANCE_KMH && kmh <= maxSpeed * 1.2 + ALLOWANCE_KMH;
  return within ? "set" : "needs-set";
}

/** The words for each status. */
export const STATUS_WORDS: Record<DecoderStatus, string> = {
  "not-set": "Not set",
  "not-measured": "Set, not measured yet",
  set: "Set",
  "needs-set": "Needs Set decoder",
};

/** What to do next, for the statuses that call for it. */
export const STATUS_ADVICE: Record<DecoderStatus, string | null> = {
  "not-set": null,
  "not-measured":
    "A decoder is judged by the passes made since its top speed was last written. Run the locomotive, then press Set decoder again.",
  set: null,
  "needs-set":
    "The estimated top speed is outside 100% to 120% of the maximum speed. Press Set decoder.",
};

/** The estimate in whole km/h rounded down and the maximum speed; the
 *  maximum speed alone where there is no estimate or no scale. */
export function speedsLine(estimated: number | null, maxSpeed: number, scale: Scale | null): string {
  const maximum = `Maximum speed ${String(maxSpeed)} km/h.`;
  if (estimated === null || scale === null) return maximum;
  return `Estimated top speed ${wholeKmh(estimated, scale)} km/h. ${maximum}`;
}

/** Where the locomotive stands for each button, on a decoder set or not. */
export function standing(set: boolean): string {
  return set
    ? "For Set decoder the locomotive stands anywhere on the railroad. For Reset decoder and Read decoder it stands on the programming track."
    : "For Set decoder the locomotive stands on the programming track.";
}

/** What each action is, as a person reads it. */
const ACTION_WORDS: Record<DecoderAction, string> = {
  setup: "Setup on the programming track",
  adjust: "Adjustment on the main",
  read: "Read on the programming track",
};

/** What the action is and how it stands. */
export function outcome(row: SetupRow): string {
  return `${ACTION_WORDS[row.action]}: ${row.state}`;
}

/** One CV a read found different. */
export function differing(difference: Difference): string {
  return `CV ${difference.cv}: record ${difference.record}, read ${difference.read}`;
}

export const NO_DIFFERENCE = "No difference from the record.";
export const NO_MAKE = "Not recorded";
export const RECOGNISE = "Recognise it";
export const MAKE_HINT = "Recognise it reads the make off the decoder. Pick one where that fails.";
export const MAKES_UNSAID = "The list of makes has not arrived yet.";

/** Why the buttons are disabled while an action runs. */
export const BUSY = "A decoder action is running.";

/** Why the buttons are disabled where `curves` has no curve row for the
 *  address. */
export function notRunning(addr: string): string {
  return `The running railroad has no locomotive at address ${addr}.`;
}

/** The refusal of a CV write `make` lists under `never`, `null` where
 *  `make` is `null` or lists no entry for it. An entry lists the write where
 *  its `cv` is `cv` and its `value` is `null` or `value`. */
export function neverRefusal(make: ListedMake | null, cv: number, value: number): string | null {
  const entry = make?.never.find((write) => write.cv === cv && (write.value ?? value) === value);
  if (make === null || entry === undefined) return null;
  return entry.value === null
    ? `Not sent: ${make.name} refuses any write of CV ${cv}.`
    : `Not sent: ${make.name} refuses the value ${value} in CV ${cv}.`;
}
