/**
 * Which cell of the timetable list (`tc-requests`) is open. The list hands
 * it the rows, a row's clicks, keys and blurs, and what a cell's words made;
 * it says which row is open, where it is, and whether its cell is an input.
 *
 * The row of the cell last clicked open is the open row (`Opened` in
 * `model/timetable.ts`). The list draws its elements apart and keeps them
 * from the click that opened it until a cell of another row opens, wherever
 * the scheduler's rows put its entry. At most one cell is open. A cell whose
 * words were refused stays open with them, and no other cell opens, until it
 * takes words or is Escaped.
 */

import type { LookEditCell, LookEditDetail } from "@rails49/look";
import type { ReactiveElement } from "lit";

import {
  asking,
  followed,
  placeOf,
  type Entry,
  type ListRow,
  type Opened,
  type Timetable,
} from "../model/timetable.js";

export class CellEditing {
  /** The entry whose row was last clicked open, `null` for none. */
  open: Opened | null = null;

  /** Whether a cell of the open row is an input. */
  editing = false;

  /** The open row's place in the rows, -1 for none. */
  at = -1;

  /** How many times another row has been opened: the key that makes the
   *  list draw the open row's elements anew. */
  rowsOpened = 0;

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

  constructor(private readonly host: ReactiveElement) {}

  /** New rows: the open row follows its entry. */
  follow(rows: readonly ListRow[]): void {
    this.open = followed(this.open, rows);
    this.editing &&= this.open !== null;
    if (this.open === null) this.refused = null;
  }

  /** Before each draw: where the open row is in `rows`. */
  place(rows: readonly ListRow[], timetable: Timetable | null): void {
    this.at = this.open === null ? -1 : placeOf(rows, timetable, this.open.entry);
  }

  /** After each draw: a row whose cell opens, and a row whose cell is an
   *  input that moves, is scrolled into the list. */
  scroll(): void {
    const shown = this.editing && this.at !== -1 ? `${this.rowsOpened}/${this.at}` : null;
    if (shown === this.shown) return;
    this.shown = shown;
    if (shown !== null) {
      this.host.renderRoot.querySelectorAll("li")[this.at]?.scrollIntoView({ block: "nearest" });
    }
  }

  /** A press on a row. */
  press(event: PointerEvent): void {
    this.pressed = (event.target as Element).closest("look-edit-cell");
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
  async clicked(event: MouseEvent, entry: Entry | undefined, open: boolean): Promise<void> {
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
      this.host.requestUpdate();
      return;
    }
    event.stopPropagation();
    if (!over(row, event)) return;
    const column = cell.parentElement!.className;
    if (!open) {
      this.open = { entry, sent: null };
      this.rowsOpened += 1;
    }
    this.editing = true;
    this.host.requestUpdate();
    await this.host.updateComplete;
    this.host.renderRoot
      .querySelectorAll("li")
      [this.at]?.querySelector<LookEditCell>(`.${column} look-edit-cell`)
      ?.click();
  }

  /** A key in the open row's cell: Escape closes it, and so do Enter and Tab
   *  unless its words were refused. */
  key(event: KeyboardEvent): void {
    if (event.key === "Escape") {
      this.editing = false;
      this.refused = null;
      this.host.requestUpdate();
    }
    if (event.key === "Enter" || event.key === "Tab") this.left();
  }

  /** The open row's cell raised its words or was left: it is closed unless
   *  they were refused. */
  left(): void {
    if (!this.raised) this.refused = null;
    if (this.refused === null) this.editing = false;
    this.raised = false;
    this.host.requestUpdate();
  }

  /** A cell raised `event`, its words refused for `reason`, `null` where
   *  they were not. */
  typed(event: CustomEvent<LookEditDetail>, reason: string | null): void {
    this.raised = true;
    this.refused = reason === null ? null : (event.target as LookEditCell);
    if (reason !== null) {
      event.preventDefault();
      event.detail.reason = reason;
    }
  }

  /** A row asked for the entry `was` to read `now`, `null` to delete it. */
  asked(was: Entry, now: Entry | null): void {
    this.open = asking(this.open, was, now);
    this.host.requestUpdate();
  }
}

/** Whether the pointer is over `row`. */
function over(row: Element, { clientX, clientY }: MouseEvent): boolean {
  const box = row.getBoundingClientRect();
  return (
    box.left <= clientX && clientX <= box.right && box.top <= clientY && clientY <= box.bottom
  );
}
