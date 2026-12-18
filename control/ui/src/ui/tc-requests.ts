/**
 * The list under the roster: the loaded timetable's entries and every request
 * the dispatcher holds, with a cancel on each request and a drag to reorder
 * the waiting ones
 * ([ADR-0080](../../../docs/adr/0080-the-waiting-requests-are-a-list-a-person-orders.md),
 * [#829](https://github.com/rails49/control/issues/829),
 * [#1356](https://github.com/rails49/control/issues/1356)).
 *
 * It sits in the run view's pane, under the roster, or beside it where the
 * pane is above the drawing. Its heading is "Timetable" and the loaded
 * timetable's name, and it stays in view: the table scrolls under it.
 *
 * The rows are a table
 * ([#1393](https://github.com/rails49/control/issues/1393)), one row per
 * entry or request, under the column headings Time, Train, To, Via,
 * State and an unlabelled action column, the same with a
 * timetable or without. With no rows the headings are drawn, and "no
 * requests" or "no entries" under them. The headings stay at the top of
 * what scrolls. A row's cells and its "waits for" line are
 * `requests-row.ts`'s.
 *
 * With no timetable loaded the rows are the requests, in the order the
 * dispatcher serves them, with Time empty. A refused
 * request has a line under its row that says which train it waits for
 * (#1114). An underway row whose cancel the dispatcher holds says where the
 * train stops in place of `underway`, and its cancel is off until the row
 * goes (#1115): the train runs on into that block first. While the railroad
 * runs without sensors an underway row also has "arrived" before its cancel,
 * for the person to say the train is in its destination block (#1323).
 *
 * With a timetable loaded the rows are the requests in the dispatcher's
 * order, then the entries still to come, then the entries that are done
 * (`listRows` in `model/timetable.ts`, #1669). An entry whose request the
 * dispatcher lists is that request's row with the entry's time, arrival
 * ends and vias. A row that is ended, rejected, cancelled or skipped is
 * dimmed. An entry's dwell and description are not shown (#2147). Each time
 * the timetable is handed in, the list is scrolled to the row of its newest
 * entry: one just recorded, or the one that went out last (`newest` and
 * `rowOf` in `model/timetable.ts`). It is not scrolled for an entry that
 * ends, or while a cell is an input.
 *
 * On an entry's row, whether the entry's or its request's, Time, To and Via
 * are look's editable cell (`look-edit-cell`,
 * [#2148](https://github.com/rails49/rails49/issues/2148)); To and Via are
 * disabled on a turn-round. A click on one opens it as an input with the
 * focus. The cell's words are checked here against the timetable and the
 * railroad's block names, which the view hands in (`edit`). Words that are no
 * time, or that `outside`, `misnamed` or `misrouted` refuses, are refused and
 * the cell stays open with them and the reason. Words that change nothing
 * ask nothing, and others raise `entry-changed`. The trash icon of an
 * entry's row raises it with no entry to read. The list is scrolled to a row
 * whose cell opens, and to one whose cell is an input that moves.
 *
 * The row of the cell last clicked open is the open row (`Opened` in
 * `model/timetable.ts`). Its elements are the same ones from the click that
 * opened it until a cell of another row is clicked, wherever the scheduler's
 * rows put its entry and whether it is the entry's row or its request's. Its
 * cell keeps the focus and the words typed in it while the rows round it
 * change, and its words go to that entry.
 *
 * A request no entry went out as has plain cells, and so does every row
 * where no session is joined, which has no trash icon either.
 *
 * It works nothing out. The requests and the timetable arrive as data
 * (`Panel.requestList`, `Panel.timetable`), the rows are `model/timetable.ts`'s
 * answer and so are which row is open, what typed words make of an entry and
 * what a drag asks: this says which cell was clicked and which row was let go
 * where, and raises `request-reordered` only where that answer is a move, so
 * a refused drag sends nothing and the row stays where it was.
 */

import type { LookEditCell, LookEditDetail } from "@rails49/look";
import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { keyed } from "lit/directives/keyed.js";

import type { TrainColour } from "../colour.generated.js";
import { timeOf } from "../model/clock.js";
import type { RequestRow } from "../model/requests.js";
import {
  asking,
  done,
  edited,
  followed,
  listRows,
  misnamed,
  misrouted,
  moving,
  newest,
  outside,
  placeOf,
  rowOf,
  type Entry,
  type ListRow,
  type Opened,
  type Timetable,
} from "../model/timetable.js";
import { cells, note, type CellField, type RowActions } from "./requests-row.js";
import { requestsStyles } from "./tc-requests.styles.js";

/** What a row asks of its entry: the entry as it reads, and as it should
 *  read, `null` to delete it. */
export interface EntryChange {
  was: Entry;
  now: Entry | null;
}

/** A row's cancel or "arrived" pressed: the request the row shows. */
export interface RequestPress {
  id: string;
}

/** A row let go somewhere else in the list: `reorder_wanted`'s payload. */
export interface RequestReorder {
  id: string;
  before: string | null;
}

@customElement("tc-requests")
export class TcRequests extends LitElement {
  static override styles = requestsStyles;

  /** The requests, in the order the dispatcher serves them. */
  @property({ attribute: false }) requests: readonly RequestRow[] = [];

  /** The loaded timetable, `null` for none. */
  @property({ attribute: false }) timetable: Timetable | null = null;

  /** Each train's colour, from the trains read, for the dot before its name
   *  (#1410). A train missing from it has its dot in the hint colour. */
  @property({ attribute: false }) colours: ReadonlyMap<string, TrainColour> = new Map();

  /** The names of the railroad's blocks, which To and Via take. */
  @property({ attribute: false }) blocks: readonly string[] = [];

  /** Whether a press means anything: only a joined session has a dispatcher
   *  to send a cancel or a move to. */
  @property({ type: Boolean }) live = false;

  /** Whether an underway row offers "arrived": only while the railroad runs
   *  without sensors, where the person says the train is in its destination
   *  block (#1323). */
  @property({ type: Boolean }) arrivable = false;

  /** The row being dragged, so it reads as picked up. */
  @state() private held: string | null = null;

  /** The rows drawn, top to bottom. */
  private rows: ListRow[] = [];

  /** The timetable last handed in, `null` for none. */
  private was: Timetable | null = null;

  /** The entry whose row was last clicked open, `null` for none. Its row
   *  keeps its elements while rows round it change. */
  @state() private open: Opened | null = null;

  /** Whether a cell of the open row is an input. */
  @state() private editing = false;

  /** The open row's place in `rows`, -1 for none. */
  private at = -1;

  /** How many times another row has been opened. */
  private opens = 0;

  /** The opening and the place of the open row last scrolled to while a
   *  cell is an input, `null` for none. */
  private shown: string | null = null;

  /** The editable cell the last press on a row was on, `null` for none. */
  private pressed: LookEditCell | null = null;

  /** The cell whose words were refused, `null` for none. It stays open, and
   *  no other cell opens, until it takes words or is Escaped. */
  private refused: LookEditCell | null = null;

  /** Whether a cell raised words since the last key or blur. */
  private raised = false;

  protected override willUpdate(changed: PropertyValues<this>): void {
    if (changed.has("requests") || changed.has("timetable")) {
      this.rows = listRows(this.timetable, this.requests);
      this.open = followed(this.open, this.rows);
      this.editing &&= this.open !== null;
      if (this.open === null) this.refused = null;
    }
    this.at = this.open === null ? -1 : placeOf(this.rows, this.timetable, this.open.entry);
  }

  /** The open row is drawn apart from the rows before and after it, and all
   *  rows with one template: its `li` and its cells are kept while rows are
   *  added, taken away or changed round it, and made again only when another
   *  row opens. */
  override render() {
    const rows = this.rows;
    const open = rows[this.at];
    const before = open === undefined ? rows : rows.slice(0, this.at);
    const after = open === undefined ? [] : rows.slice(this.at + 1);
    return html`
      ${this.heading()}
      <div class="table">
        <div class="columns">
          <span class="time">Time</span>
          <span class="train">Train</span>
          <span class="way">To</span>
          <span class="via">Via</span>
          <span class="state">State</span>
          <span class="action"></span>
        </div>
        ${rows.length === 0
          ? html`<p class="hint">${this.timetable === null ? "no requests" : "no entries"}</p>`
          : html`
              <ul>
                ${before.map((row) => this.row(row, false))}
                ${open === undefined ? nothing : keyed(this.opens, this.row(open, true))}
                ${after.map((row) => this.row(row, false))}
              </ul>
            `}
      </div>
    `;
  }

  /** A row whose cell opens, and a row whose cell is an input that moves,
   *  is scrolled into the list. Each timetable handed in scrolls the list to
   *  its newest entry (`newest`), unless a cell is an input. */
  protected override updated(changed: PropertyValues<this>): void {
    const shown = this.editing && this.at !== -1 ? `${this.opens}/${this.at}` : null;
    if (shown !== this.shown) {
      this.shown = shown;
      if (shown !== null) {
        this.renderRoot.querySelectorAll("li")[this.at]?.scrollIntoView({ block: "nearest" });
      }
    }
    if (!changed.has("timetable")) return;
    const at = newest(this.was, this.timetable);
    this.was = this.timetable;
    if (at === null || this.editing) return;
    const row = rowOf(this.rows, this.timetable!.entries[at]!);
    this.renderRoot.querySelectorAll("li")[row]?.scrollIntoView({ block: "start" });
  }

  /** "Timetable", and the loaded timetable's name beside it. The run view
   *  puts the heading's controls in the slot (`tc-timetable-controls`). */
  private heading() {
    return html`
      <header>
        <h2>Timetable</h2>
        ${this.timetable === null
          ? nothing
          : html`<span class="name">${this.timetable.name}</span>`}
        <slot name="controls"></slot>
      </header>
    `;
  }

  /**
   * One row: its cells and its "waits for" line (`requests-row.ts`).
   *
   * - An entry that is not out, or whose request the dispatcher does not
   *   list, is no request, so it has no cancel and is not picked up.
   * - A waiting request can be picked up; an underway one cannot, having
   *   started.
   *
   * `open` is the open row, whose cell may be an input.
   */
  private row(row: ListRow, open: boolean) {
    const { entry, request } = row;
    const pickable = this.live && request?.state === "waiting";
    const colour = this.colours.get(request?.train ?? entry!.train);
    const classes =
      request === undefined
        ? ["still", done(row) ? "done" : ""]
        : [request.state, this.held === request.id ? "held" : "", pickable ? "" : "still"];
    if (open && this.editing) classes.push("editing");
    return html`
      <li
        data-id=${ifDefined(request?.id)}
        class=${classes.filter(Boolean).join(" ")}
        @pointerdown=${(event: PointerEvent) => this.pick(event, request)}
        @pointerup=${(event: PointerEvent) => this.drop(event, request?.id)}
        @pointercancel=${() => (this.held = null)}
        @click=${{ handleEvent: (event: MouseEvent) => this.clicked(event, entry, open), capture: true }}
        @keydown=${(event: KeyboardEvent) => open && this.key(event)}
        @sl-blur=${() => open && this.left()}
      >
        ${cells(row, this.actions(), colour)} ${note(row)}
      </li>
    `;
  }

  /** What a row's buttons need: whether a press means anything, and what
   *  each press raises. */
  private actions(): RowActions {
    return {
      live: this.live,
      arrivable: this.arrivable,
      arrived: (id) => this.arrived(id),
      cancel: (id) => this.cancel(id),
      edit: (event, entry, field) => this.edit(event, entry, field),
      remove: (entry) => this.ask(entry, null),
    };
  }

  /**
   * A click on a row, heard before its cells hear it. On an editable cell of
   * an entry's row that is not disabled it opens that cell. The cell is the
   * one clicked, or the one pressed where the row captured the pointer.
   *
   * The cell opens in the open row, which keeps its elements: a click on a
   * cell of another row makes that row the open one, and the cell is opened
   * once it is drawn there. A click where the pointer is off the row opens
   * nothing: a row that is picked up captures the pointer, and a browser may
   * send it the click that ends a drag.
   */
  private async clicked(event: MouseEvent, entry: Entry | undefined, open: boolean) {
    const row = event.currentTarget as Element;
    const target = event.target as Element;
    const hit = target.closest("look-edit-cell");
    const cell = hit ?? (target === row && this.pressed !== null && over(this.pressed, event) ? this.pressed : null);
    this.pressed = null;
    if (this.refused !== null && cell !== null && cell !== this.refused) {
      event.stopPropagation();
      return;
    }
    if (entry === undefined || cell === null || cell.disabled) return;
    if (open && hit !== null) {
      this.editing = true;
      return;
    }
    event.stopPropagation();
    if (!over(row, event)) return;
    const column = cell.parentElement!.className;
    if (!open) {
      this.open = { entry, sent: null };
      this.opens += 1;
    }
    this.editing = true;
    await this.updateComplete;
    this.renderRoot
      .querySelectorAll("li")
      [this.at]?.querySelector<LookEditCell>(`.${column} look-edit-cell`)
      ?.click();
  }

  /** A key in the open row's cell: Escape closes it, and so do Enter and Tab
   *  unless its words were refused. */
  private key(event: KeyboardEvent): void {
    if (event.key === "Escape") {
      this.editing = false;
      this.refused = null;
    }
    if (event.key === "Enter" || event.key === "Tab") this.left();
  }

  /** The open row's cell raised its words or was left: it is closed unless
   *  they were refused. */
  private left(): void {
    if (!this.raised) this.refused = null;
    if (this.refused === null) this.editing = false;
    this.raised = false;
  }

  /**
   * Words typed in the cell of `field` of `was`'s row, checked: a time that
   * is no time, or words `outside`, `misnamed` or `misrouted` refuses, are
   * refused and the cell stays open, with the check's reason. Words that
   * change nothing (`edited`) ask nothing, and any others raise
   * `entry-changed`.
   */
  private edit(event: CustomEvent<LookEditDetail>, was: Entry, field: CellField): void {
    const { words } = event.detail;
    const now = edited(was, field, words);
    const why =
      now === null
        ? field === "at" && timeOf(words) === null
          ? ""
          : null
        : field === "at"
          ? this.timetable && outside(this.timetable, words)
          : field === "to"
            ? misnamed(this.blocks, words)
            : misrouted(this.blocks, words);
    this.raised = true;
    this.refused = why === null ? null : (event.target as LookEditCell);
    if (why !== null) {
      event.preventDefault();
      event.detail.reason = why;
    } else if (now !== null) {
      this.ask(was, now);
    }
  }

  /** What a row asks of `was`. The event goes on to the view, which sends
   *  it. */
  private ask(was: Entry, now: Entry | null): void {
    this.open = asking(this.open, was, now);
    this.dispatchEvent(
      new CustomEvent<EntryChange>("entry-changed", {
        detail: { was, now },
        bubbles: true,
        composed: true,
      }),
    );
  }

  /** A press on a waiting request's row takes hold of it. The row captures
   *  the pointer, so the release lands here wherever it happens. */
  private pick(event: PointerEvent, request: RequestRow | undefined): void {
    this.pressed = (event.target as Element).closest("look-edit-cell");
    if (event.button !== 0 || !this.live || request?.state !== "waiting") return;
    (event.currentTarget as Element).setPointerCapture?.(event.pointerId);
    this.held = request.id;
  }

  /** The release: the row lands in front of the first row whose middle is
   *  below the pointer, or at the end below them all. */
  private drop(event: PointerEvent, id: string | undefined): void {
    if (id === undefined || this.held !== id) return;
    this.held = null;
    const boxes = [...this.renderRoot.querySelectorAll("li")].map((row) =>
      row.getBoundingClientRect(),
    );
    const below = boxes.findIndex((box) => event.clientY < box.top + box.height / 2);
    this.move(id, below === -1 ? boxes.length : below);
  }

  /** The row of request `id` let go at position `at` of the list: one
   *  `request-reordered`, or nothing where the drag is refused or moves
   *  nothing (`model/timetable.ts`). */
  move(id: string, at: number): void {
    const wanted = moving(this.rows, this.requests, id, at);
    if (wanted === null) return;
    this.dispatchEvent(
      new CustomEvent<RequestReorder>("request-reordered", {
        detail: { id, before: wanted.before },
        bubbles: true,
        composed: true,
      }),
    );
  }

  private cancel(id: string): void {
    this.dispatchEvent(
      new CustomEvent<RequestPress>("request-cancelled", {
        detail: { id },
        bubbles: true,
        composed: true,
      }),
    );
  }

  private arrived(id: string): void {
    this.dispatchEvent(
      new CustomEvent<RequestPress>("request-arrived", {
        detail: { id },
        bubbles: true,
        composed: true,
      }),
    );
  }
}

/** Whether the pointer is over `row`. */
function over(row: Element, { clientX, clientY }: MouseEvent): boolean {
  const box = row.getBoundingClientRect();
  return (
    box.left <= clientX && clientX <= box.right && box.top <= clientY && clientY <= box.bottom
  );
}

declare global {
  interface HTMLElementTagNameMap {
    "tc-requests": TcRequests;
  }
}
