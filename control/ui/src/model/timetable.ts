/**
 * The loaded timetable, as the Run view lists it
 * ([#1345](https://github.com/rails49/control/issues/1345),
 * [#1356](https://github.com/rails49/control/issues/1356)).
 *
 * No DOM. The scheduler says which timetable is loaded and what became of
 * each entry on `tc49/schedule/state/timetable` (BUS.md), and `timetableOf`
 * reads of that row what the page shows. An entry's `ended` is not read. Its
 * `start`, its `repeat` and each entry's `at` are in the time form
 * `model/clock.ts` reads, `[<day>d]HH:MM`
 * ([#1363](https://github.com/rails49/control/issues/1363)).
 *
 * `listRows` works out the list from that timetable and the dispatcher's
 * request rows (`model/requests.ts`), top to bottom
 * ([#1669](https://github.com/rails49/control/issues/1669)):
 *
 * - each request the dispatcher lists, in the order it serves them. A
 *   request an entry names as its `request` carries that entry;
 * - then each entry that is not done and has no row above, `held`, `later`,
 *   or `out` where the dispatcher does not list its request, in order of
 *   round and then of place in the timetable;
 * - then each entry that is done and has no row above, in the timetable's
 *   order.
 *
 * An entry whose request the dispatcher lists has one row, the request's.
 * With no timetable loaded the list is the request rows.
 *
 * A waiting request's row is dragged to reorder it, as in the request list,
 * and `moving` says what a drag asks the dispatcher. An entry that is not out
 * is no request and is not dragged. `newest` is the entry the list is
 * scrolled to when the scheduler says a new row, and `rowOf` is its row.
 *
 * An entry's time, arrival ends and vias are cells of its row that a person
 * types in ([#2148](https://github.com/rails49/rails49/issues/2148)).
 * `entryTyped` is what typed words make of an entry: the entry as it should
 * read, nothing, or why they are refused. Under it, `edited` is the entry
 * with what a person typed in one of them, `outside` why a typed time is not
 * within the timetable's repeat, `misnamed` why typed arrival ends are
 * refused, `misrouted` why typed vias are, and `same` is whether two entries
 * are equal as the scheduler compares them. The row
 * of the cell last clicked open is `Opened`: `asking` is what a change a row
 * asked for makes of it, and `followed` where it is when the scheduler says
 * new rows. Entries carry no id, so the open row is the first in the
 * timetable whose entry reads the same (`placeOf`).
 *
 * `starts` is each train's start cell in the roster: the block the loaded
 * timetable starts it in, and whether it is in place there. That block, with
 * its facing and leading end, is where the train stood at the stop while the
 * row has `stop`, and what the timetable records otherwise. `startShown` is whether the roster has
 * those cells at all, in `starting` and in `stopped`. `repeatRefused` is why
 * a length is refused as its repeat, and `typedRepeatRefused` why the Repeat
 * dialog sends nothing for what a person typed.
 */

import { DAY_S, timeOf, written } from "./clock.js";
import { reordering, type RequestRow } from "./requests.js";
import { trackLive, type Power } from "./trace.js";

/** The three phases of a loaded timetable (BUS.md). A running timetable
 *  repeats and never ends, and a stopped one releases no entry. */
export type Phase = "starting" | "running" | "stopped";

/** What became of an entry (BUS.md): `later`, its time has not come; `held`,
 *  due and waiting on its train; `out`, gone to the dispatcher as a request;
 *  and the four it ends in. */
export type EntryState =
  | "later"
  | "held"
  | "out"
  | "ended"
  | "rejected"
  | "cancelled"
  | "skipped";

const PHASES: ReadonlySet<string> = new Set(["starting", "running", "stopped"]);

const STATES: ReadonlySet<string> = new Set([
  "later",
  "held",
  "out",
  "ended",
  "rejected",
  "cancelled",
  "skipped",
]);

/** An entry as the timetable document lists it (docs/store/LAYOUT.md): its
 *  time in the time form, `"06:00"` or `"1d01:00"`, its train, and `to`, the arrival ends, or `turn` on a
 *  turn-round. `dwell`, whole fast-clock minutes, and `description` are left
 *  out where the document leaves them out. */
export interface Entry {
  at: string;
  train: string;
  to?: string[];
  turn?: true;
  /** The vias in route order, each a list of ends written as in `to`; left
   *  out where the entry has none. */
  via?: string[][];
  dwell?: number;
  description?: string;
}

/** An entry as the state row lists it: the document's fields, and what became
 *  of it. */
export interface Scheduled {
  entry: Entry;
  state: EntryState;
  /** The round `state` is for, from 0
   *  ([#1367](https://github.com/rails49/control/issues/1367)). */
  round: number;
  /** The id of the request it went out as, kept after that request ends. */
  request?: string;
}

/** Where a train stands at a timetable's start: its block, its facing,
 *  `A-to-B` or `B-to-A`, and its leading end. */
export interface TrainStart {
  at: string;
  facing: string;
  leading: "head" | "rear";
}

/** The loaded timetable, as `tc49/schedule/state/timetable` says it. */
export interface Timetable {
  name: string;
  phase: Phase;
  /** Whether a drag or a turn-round adds an entry. */
  record: boolean;
  /** Its start, a time on day 0, in fast seconds. */
  start: number;
  /** The time from its start to where it begins again, in fast seconds,
   *  greater than 0. Each entry's time is from `start` to before `start`
   *  plus `repeat`. */
  repeat: number;
  trains: Record<string, TrainStart>;
  /** Where it was stopped, from a stop until it next goes on: `at`, the
   *  clock's time in the time form, and where each train stood. */
  stop?: { at: string; trains: Record<string, TrainStart> };
  /** In timetable order. */
  entries: Scheduled[];
}

/** A `state/timetable` payload read: the loaded timetable, `null` where the
 *  row says none is loaded, and `undefined` where the row cannot be read. */
export function timetableOf(said: Record<string, unknown>): Timetable | null | undefined {
  const { timetable, phase, record, start, repeat, trains, stop, entries } = said;
  if (timetable === null) return null;
  const begins = typeof start === "string" ? timeOf(start) : null;
  const length = typeof repeat === "string" ? timeOf(repeat) : null;
  if (
    typeof timetable !== "string" ||
    typeof phase !== "string" ||
    !PHASES.has(phase) ||
    typeof record !== "boolean" ||
    begins === null ||
    begins >= DAY_S ||
    length === null ||
    length === 0 ||
    !Array.isArray(entries)
  ) {
    return undefined;
  }
  const starts = startsOf(trains);
  const stopped = stop === undefined ? undefined : stopOf(stop);
  const read = (entries as unknown[]).map(scheduledOf);
  if (starts === null || stopped === null || read.includes(null)) return undefined;
  return {
    name: timetable,
    phase: phase as Phase,
    record,
    start: begins,
    repeat: length,
    trains: starts,
    ...(stopped === undefined ? {} : { stop: stopped }),
    entries: read as Scheduled[],
  };
}

/** One row of the list: an entry, a request, or an entry with the request
 *  it went out as. */
export interface ListRow {
  /** The entry's document fields, on an entry's row. The row holds the
   *  timetable's own object, so `rowOf` finds it. */
  entry?: Entry;
  /** What became of the entry, on an entry's row. */
  state?: EntryState;
  /** The request's row, on a request no entry went out as and on an entry
   *  whose request the dispatcher lists. */
  request?: RequestRow;
}

/** The list's rows, top to bottom. `requests` is the dispatcher's list in
 *  the order it serves them (`requestRows`). */
export function listRows(
  timetable: Timetable | null,
  requests: readonly RequestRow[],
): ListRow[] {
  if (timetable === null) return requests.map((request) => ({ request }));
  const { entries } = timetable;
  const listed = new Set(requests.map(({ id }) => id));
  const rest = entries.filter(({ request }) => request === undefined || !listed.has(request));
  const coming = rest
    .filter((scheduled) => !DONE.has(scheduled.state))
    .sort((a, b) => a.round - b.round);
  return [
    ...requests.map((request) => {
      const named = entries.find((scheduled) => scheduled.request === request.id);
      return named === undefined
        ? { request }
        : { entry: named.entry, state: named.state, request };
    }),
    ...[...coming, ...rest.filter(({ state }) => DONE.has(state))].map(({ entry, state }) => ({
      entry,
      state,
    })),
  ];
}

const DONE: ReadonlySet<EntryState | undefined> = new Set([
  "ended",
  "rejected",
  "cancelled",
  "skipped",
]);

/** Whether a row's entry is done in its round: ended, rejected, cancelled or
 *  skipped. A request no entry went out as never is. */
export function done(row: ListRow): boolean {
  return DONE.has(row.state);
}

const GONE: ReadonlySet<EntryState> = new Set(["out", "ended", "rejected", "cancelled"]);

/**
 * The place among `now`'s entries of the newest entry once the scheduler's
 * row `was` is followed by `now`, `null` for none
 * ([#1385](https://github.com/rails49/control/issues/1385)). The list is
 * scrolled to that entry's row, wherever `listRows` puts it (`rowOf`).
 *
 * An entry has gone out when it is `out`, `ended`, `rejected` or
 * `cancelled`. A newest entry has gone out and is one `was` does not list,
 * or lists as not gone out, or in an earlier round. `was` lists an entry
 * that reads the same (`same`), or that went out as the same request: a
 * changed entry keeps its request. Where several are newest, it is the last
 * of them in the timetable's order.
 *
 * With no `was`, or `was` another timetable by its name, the row is the last
 * entry gone out in the highest round any entry has gone out in, and none
 * where no entry has. A request no entry went out as is never the row.
 */
export function newest(was: Timetable | null, now: Timetable | null): number | null {
  if (now === null) return null;
  const gone = now.entries.map(({ state }) => GONE.has(state));
  let at = -1;
  if (was === null || was.name !== now.name) {
    const top = Math.max(...now.entries.filter((_, i) => gone[i]).map(({ round }) => round));
    now.entries.forEach(({ round }, i) => {
      if (gone[i] && round === top) at = i;
    });
  } else {
    now.entries.forEach(({ entry, round, request }, i) => {
      if (!gone[i]) return;
      const listed = was.entries.find(
        (old) => same(old.entry, entry) || (request !== undefined && old.request === request),
      );
      if (listed === undefined || !GONE.has(listed.state) || listed.round < round) at = i;
    });
  }
  return at === -1 ? null : at;
}

/** The place in `rows` of the row of `scheduled`, one of the entries of the
 *  timetable `rows` were worked out from (`listRows`), -1 for none. */
export function rowOf(rows: readonly ListRow[], scheduled: Scheduled): number {
  return rows.findIndex((row) => row.entry === scheduled.entry);
}

/**
 * What letting the row of request `id` go at position `at` of the list asks
 * for, `reorder_wanted`'s `before`, or `null` where the drag is refused or
 * moves nothing.
 *
 * `at` counts `rows` from the top, as `reordering` counts the request list.
 * The row lands in front of the first waiting request from there on, `null`
 * for the end, and `reordering` judges that move in `requests`, the
 * dispatcher's order. Entries that are not out are passed over: they are no
 * requests and the dispatcher orders none of them.
 */
export function moving(
  rows: readonly ListRow[],
  requests: readonly RequestRow[],
  id: string,
  at: number,
): { before: string | null } | null {
  const next = rows
    .slice(Math.max(0, at))
    .find(({ request }) => request?.state === "waiting" && request.id !== id)?.request;
  const place = requests.findIndex((request) => request.id === next?.id);
  return reordering(requests, id, place === -1 ? requests.length : place);
}

/** The fields of an entry a person types in its open row. */
export type Field = "at" | "to" | "via" | "dwell" | "description";

/**
 * `entry` with `words` typed in one field of its open row, `entry_wanted`'s
 * `now`, or `null` where nothing is to be sent: the words are no value for
 * that field, or the entry reads the same with them.
 *
 * - A time is read and said as `model/clock.ts` reads and writes one:
 *   `0d06:10` is said as `06:10`.
 * - Arrival ends are the words split at commas, in the order typed, the
 *   space round each dropped and an empty part left out. Only an entry with
 *   `to` has them. Any words are read as ends here. `misnamed` says why ends
 *   are refused.
 * - Vias are the words split at `>`, in route order, and each part split
 *   into ends as arrival ends are. Only an entry with `to` has them. Emptied,
 *   the key is left out. Any words are read as vias here, a part with no end
 *   being a via with none. `misrouted` says why vias are refused.
 * - A dwell is whole minutes in digits, 0 or more, and only an entry with
 *   `to` has one. Emptied it is 0, and 0 is the key left out.
 * - A description is the words with the space round them dropped. Emptied,
 *   the key is left out.
 */
export function edited(entry: Entry, field: Field, words: string): Entry | null {
  const typed = words.trim();
  const { via, dwell, description, ...rest } = entry;
  let now: Entry;
  if (field === "at") {
    const time = timeOf(typed);
    if (time === null) return null;
    now = { ...entry, at: written(time) };
  } else if (field === "to") {
    if (entry.to === undefined) return null;
    now = { ...entry, to: endsIn(typed) };
  } else if (field === "via") {
    if (entry.to === undefined) return null;
    now = {
      ...rest,
      ...(typed === "" ? {} : { via: viasIn(typed) }),
      ...(dwell === undefined ? {} : { dwell }),
      ...(description === undefined ? {} : { description }),
    };
  } else if (field === "dwell") {
    if (entry.to === undefined || !/^\d*$/.test(typed)) return null;
    const minutes = Number(typed);
    now = {
      ...rest,
      ...(via === undefined ? {} : { via }),
      ...(minutes === 0 ? {} : { dwell: minutes }),
      ...(description === undefined ? {} : { description }),
    };
  } else {
    now = {
      ...rest,
      ...(via === undefined ? {} : { via }),
      ...(dwell === undefined ? {} : { dwell }),
      ...(typed === "" ? {} : { description: typed }),
    };
  }
  return same(entry, now) ? null : now;
}

/** What `words` typed in the cell of `field` make of `entry`: the entry as it
 *  should read (`edited`); `null` where they change nothing; or why they are
 *  refused, from `outside`, `misnamed` or `misrouted` against `timetable` and
 *  `blocks`, the railroad's block names, and `""` for a time that is no time. */
export function entryTyped(
  entry: Entry,
  field: Field,
  words: string,
  timetable: Pick<Timetable, "start" | "repeat">,
  blocks: readonly string[],
): Entry | string | null {
  const now = edited(entry, field, words);
  if (now === null) return field === "at" && timeOf(words) === null ? "" : null;
  const why =
    field === "at"
      ? outside(timetable, words)
      : field === "to"
        ? misnamed(blocks, words)
        : field === "via"
          ? misrouted(blocks, words)
          : null;
  return why ?? now;
}

/** Why `words` typed as an entry's time are refused, `null` where they are
 *  no time (`edited` asks nothing for them) or a time within `timetable`'s
 *  repeat, from its start to before its start plus its repeat. The scheduler
 *  drops an entry outside (BUS.md). The words name the range: "before the
 *  start 06:00", or "after the last minute, 1d05:59", the start plus the
 *  repeat less one minute. */
export function outside(
  { start, repeat }: Pick<Timetable, "start" | "repeat">,
  words: string,
): string | null {
  const time = timeOf(words);
  if (time === null) return null;
  if (time < start) return `before the start ${written(start)}`;
  if (time >= start + repeat) return `after the last minute, ${written(start + repeat - 60)}`;
  return null;
}

/** Why `words` typed as an entry's arrival ends are refused, `null` where
 *  they are good ends of `blocks`, the railroad's block names. The words
 *  name what is wrong with the first end that is: "no arrival end" for
 *  none, "b.C: the end is A or B", "the railroad has no block z", or "b is
 *  named twice", which `b, b.A` is too. A comma with nothing after it adds
 *  no end. */
export function misnamed(blocks: readonly string[], words: string): string | null {
  const ends = endsIn(words);
  if (ends.length === 0) return "no arrival end";
  return wrongEnd(blocks, ends);
}

/** Why `words` typed as an entry's vias are refused, `null` where they are
 *  none or good vias of `blocks`. The words name what is wrong with the first
 *  via that is: "a via names no end" for a via with none, and otherwise as
 *  `misnamed` names its ends. A block may be named in two vias. */
export function misrouted(blocks: readonly string[], words: string): string | null {
  if (words.trim() === "") return null;
  for (const ends of viasIn(words)) {
    const why = ends.length === 0 ? "a via names no end" : wrongEnd(blocks, ends);
    if (why !== null) return why;
  }
  return null;
}

/** What is wrong with the first of `ends` that is wrong, `null` for none. */
function wrongEnd(blocks: readonly string[], ends: readonly string[]): string | null {
  const named = new Set<string>();
  for (const end of ends) {
    const [block = "", letter] = end.split(/\.(.*)/);
    if (letter !== undefined && letter !== "A" && letter !== "B") {
      return `${end}: the end is A or B`;
    }
    if (!blocks.includes(block)) return `the railroad has no block ${block}`;
    if (named.has(block)) return `${block} is named twice`;
    named.add(block);
  }
  return null;
}

/** The arrival ends in `words`: split at commas, the space round each
 *  dropped, and none for a part that is empty. */
function endsIn(words: string): string[] {
  return words
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part !== "");
}

/** The vias in `words`: split at `>`, each part split into ends as `endsIn`
 *  does. */
function viasIn(words: string): string[][] {
  return words.split(">").map(endsIn);
}

/** Vias as the Via field writes them: `b_1, b_2 > c_1`. */
export function viaWords(via: readonly (readonly string[])[]): string {
  return via.map((ends) => ends.join(", ")).join(" > ");
}

/** Whether two entries are equal in every field of the document, vias left
 *  out being none, a dwell left out being 0 and a description left out being
 *  empty: the scheduler's
 *  rule for the entry `entry_wanted` names (BUS.md). */
export function same(a: Entry, b: Entry): boolean {
  return (
    a.at === b.at &&
    a.train === b.train &&
    JSON.stringify(a.to) === JSON.stringify(b.to) &&
    JSON.stringify(a.via ?? []) === JSON.stringify(b.via ?? []) &&
    (a.dwell ?? 0) === (b.dwell ?? 0) &&
    (a.description ?? "") === (b.description ?? "")
  );
}

/** The entry whose row is open in the list: the row of the cell last
 *  clicked open ([#2148](https://github.com/rails49/rails49/issues/2148)).
 *  One row is open at a time. */
export interface Opened {
  /** The entry as the scheduler's row lists it. */
  entry: Entry;
  /** The entry as the last change asked of it reads, `null` once the
   *  scheduler's row lists it so. */
  sent: Entry | null;
}

/** The place in `rows`, worked out from `timetable` (`listRows`), of the row
 *  of the first entry in the timetable's order that reads as `entry`, -1 for
 *  none. The scheduler changes the first too (BUS.md). */
export function placeOf(
  rows: readonly ListRow[],
  timetable: Timetable | null,
  entry: Entry,
): number {
  const first = timetable?.entries.find((scheduled) => same(scheduled.entry, entry));
  return first === undefined ? -1 : rowOf(rows, first);
}

/** Whether a row's entry reads as `entry`. */
function lists(rows: readonly ListRow[], entry: Entry): boolean {
  return rows.some((row) => row.entry !== undefined && same(row.entry, entry));
}

/** What is open after a row asked for the entry `was` to read `now`, `null`
 *  to delete it. Asked of the open row's entry, a deleted entry's row is
 *  closed at once, and a changed one is kept as asked, to find its row
 *  again. Asked of another entry, the open row stays as it is. */
export function asking(open: Opened | null, was: Entry, now: Entry | null): Opened | null {
  if (open === null || !same(open.entry, was)) return open;
  return now === null ? null : { ...open, sent: now };
}

/** What is open in new rows. A change the scheduler took is in them: the
 *  entry reads as the change asked, and may be at another place. An entry no
 *  row lists is open no more. */
export function followed(open: Opened | null, rows: readonly ListRow[]): Opened | null {
  if (open === null) return null;
  if (open.sent !== null && lists(rows, open.sent)) {
    return { entry: open.sent, sent: null };
  }
  return lists(rows, open.entry) ? open : null;
}

/** A train's start cell in the roster: the block the loaded timetable starts
 *  it in, and whether it is in place there. `met`, it stands in that block
 *  with its facing and leading end both as recorded or both opposite, so it
 *  points the recorded way; `missed`, it is off the layout, in another block,
 *  crossing a transit, or in that block pointing the other way. */
export interface Start {
  block: string;
  state: "met" | "missed";
}

/** Whether the roster shows where the loaded timetable starts its trains:
 *  while its phase is `starting` or `stopped`, and not while it runs. */
export function startShown(timetable: Timetable | null): timetable is Timetable {
  return timetable?.phase === "starting" || timetable?.phase === "stopped";
}

/**
 * Each train's start cell, by train
 * ([#1357](https://github.com/rails49/control/issues/1357),
 * [#1392](https://github.com/rails49/control/issues/1392),
 * [#1676](https://github.com/rails49/control/issues/1676)). The block is the
 * one `stop.trains` names where the timetable has `stop`, and the one
 * `trains` names otherwise. A train with no such block has none.
 *
 * `placed` is each train on the layout and the block it stands in, `null`
 * while it crosses a transit. `lies` is each train's block, facing and
 * leading end as the scheduler last said them.
 *
 * None unless `startShown`.
 */
export function starts(
  timetable: Timetable | null,
  placed: readonly { train: string; block: string | null }[],
  lies: ReadonlyMap<string, TrainStart>,
): Map<string, Start> {
  const cells = new Map<string, Start>();
  if (!startShown(timetable)) return cells;
  const where = new Map(placed.map(({ train, block }) => [train, block]));
  for (const [train, start] of Object.entries((timetable.stop ?? timetable).trains)) {
    const lie = lies.get(train);
    const met =
      where.get(train) === start.at &&
      lie?.at === start.at &&
      (lie.facing === start.facing) === (lie.leading === start.leading);
    cells.set(train, { block: start.at, state: met ? "met" : "missed" });
  }
  return cells;
}

/**
 * Why a name cannot name a timetable, `null` for one that can
 * ([#1357](https://github.com/rails49/control/issues/1357)). The timetable
 * document takes a name that is not empty, has no `/` and does not start
 * with `.` (docs/store/LAYOUT.md), and the scheduler drops a gesture with any
 * other. `taken` is the names a rename may not use: the scheduler drops a
 * rename to a name the store has.
 */
export function nameRefused(name: string, taken: readonly string[] = []): string | null {
  if (name === "") return "a timetable needs a name";
  if (name.includes("/") || name.startsWith(".")) return `'${name}' cannot name a timetable`;
  if (taken.includes(name)) return `'${name}' is already a timetable`;
  return null;
}

/** Why `repeat`, a length in fast seconds, is refused as `timetable`'s
 *  repeat, `null` where the scheduler takes it
 *  ([#1368](https://github.com/rails49/control/issues/1368)): it is 0, or the
 *  latest entry falls at or after the start plus `repeat`. The words then
 *  name that entry's time and the shortest repeat that fits, its offset from
 *  the start plus one minute. */
export function repeatRefused(
  timetable: { start: number; entries: readonly { entry: Pick<Entry, "at"> }[] },
  repeat: number,
): string | null {
  if (repeat === 0) return "a repeat is longer than 00:00";
  const latest = Math.max(...timetable.entries.map(({ entry }) => timeOf(entry.at) ?? 0));
  if (latest < timetable.start + repeat) return null;
  return `the latest entry is at ${written(latest)}, so the shortest repeat is ${written(
    latest - timetable.start + 60,
  )}`;
}

/** Why the Repeat dialog sends nothing for `words` typed as `timetable`'s
 *  repeat, `null` where it sends them: they are no length, `repeatRefused`
 *  refuses the length, or track power is on (`powered`). With no timetable
 *  loaded only the words and the power are checked. */
export function typedRepeatRefused(
  timetable: Parameters<typeof repeatRefused>[0] | null,
  words: string,
  power: Power | null,
): string | null {
  const length = timeOf(words);
  if (length === null) return `'${words.trim()}' is no length: write [<day>d]HH:MM`;
  const short = timetable === null ? null : repeatRefused(timetable, length);
  return short ?? (powered(power) || null);
}

/** Why a new timetable and a load are not asked for, `""` where they are:
 *  the scheduler takes either only while track power reads `off` (BUS.md). A
 *  supply not yet heard shuts neither, as it shuts no view (`shut` in
 *  `model/views.ts`). */
export function powered(power: Power | null): string {
  return trackLive(power) ? "track power is on" : "";
}

function startsOf(trains: unknown): Record<string, TrainStart> | null {
  if (!mapping(trains)) return null;
  const starts: Record<string, TrainStart> = {};
  for (const [train, stands] of Object.entries(trains)) {
    if (!mapping(stands)) return null;
    const { at, facing, leading } = stands;
    if (typeof at !== "string" || typeof facing !== "string") return null;
    if (leading !== "head" && leading !== "rear") return null;
    starts[train] = { at, facing, leading };
  }
  return starts;
}

function stopOf(stop: unknown): Timetable["stop"] | null {
  if (!mapping(stop)) return null;
  const { at, trains } = stop;
  const starts = startsOf(trains);
  if (typeof at !== "string" || timeOf(at) === null || starts === null) return null;
  return { at, trains: starts };
}

function scheduledOf(listed: unknown): Scheduled | null {
  if (!mapping(listed)) return null;
  const { at, train, to, turn, via, dwell, description, state, round, request } = listed;
  if (typeof at !== "string" || timeOf(at) === null || typeof train !== "string") return null;
  if (typeof state !== "string" || !STATES.has(state)) return null;
  if (typeof round !== "number" || !Number.isInteger(round) || round < 0) return null;
  // A turn-round has no arrival ends.
  const ends = to === undefined ? null : strings(to) && to.length > 0 ? to : undefined;
  if (ends === undefined || (ends === null && turn !== true)) return null;
  if (via !== undefined && !(Array.isArray(via) && via.every(strings))) return null;
  if (dwell !== undefined && typeof dwell !== "number") return null;
  if (description !== undefined && typeof description !== "string") return null;
  if (request !== undefined && typeof request !== "string") return null;
  return {
    entry: {
      at,
      train,
      ...(ends === null ? { turn: true as const } : { to: ends }),
      ...(via === undefined ? {} : { via: via as string[][] }),
      ...(dwell === undefined ? {} : { dwell }),
      ...(description === undefined ? {} : { description }),
    },
    state: state as EntryState,
    round,
    ...(request === undefined ? {} : { request }),
  };
}

function mapping(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}
