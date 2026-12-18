/** Dispatches `type` from `el`; false where a listener cancelled a `cancelable` one. */
export function fire(el, type, detail, cancelable = false) {
    return el.dispatchEvent(new CustomEvent(type, { detail, bubbles: true, composed: true, cancelable }));
}
/** A press, with the Shift key a click or key press carried. */
export const firePress = (el, e) => fire(el, 'look-press', { shiftKey: e.shiftKey ?? false });
