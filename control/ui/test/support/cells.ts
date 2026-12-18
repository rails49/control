/**
 * The timetable list's cells as a person reads them. An editable cell
 * (`look-edit-cell`) draws its words in its own shadow root, so a cell's
 * `textContent` leaves them out.
 */

import type { LookEditCell } from "@rails49/look";

/** The words a cell shows: its text, with each editable cell's `value` in
 *  its place, the space round them trimmed. */
export function read(cell: Element): string {
  return words(cell).replace(/\s+/g, " ").trim();
}

function words(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent ?? "";
  if (node instanceof Element && node.localName === "look-edit-cell") {
    return (node as LookEditCell).value;
  }
  return [...node.childNodes].map(words).join("");
}
