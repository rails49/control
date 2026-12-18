/** What every `look-press` carries. */
export interface LookPressDetail {
  readonly shiftKey: boolean;
}

/** What `look-view` carries: the view asked for. */
export interface LookViewDetail {
  readonly name: string;
}

export type PowerState = 'on' | 'off' | 'stopped';

/** What `look-power` shows: a state asked for, or the app turning power off once trains are at rest. */
export type PowerShown = PowerState | 'draining';

/** What `look-power` carries: the state asked for. */
export interface LookPowerDetail {
  readonly state: PowerState;
}

/** What `look-gap-move` carries: the pointer's client point. */
export interface LookGapMoveDetail {
  readonly x: number;
  readonly y: number;
}

/**
 * What `look-edit` carries: the words typed. A listener that refuses them
 * calls `preventDefault()` and may set `reason`, which the cell shows under
 * them.
 */
export interface LookEditDetail {
  readonly words: string;
  reason: string;
}

/** Dispatches `type` from `el`; false where a listener cancelled a `cancelable` one. */
export function fire<T>(el: HTMLElement, type: string, detail: T, cancelable = false) {
  return el.dispatchEvent(new CustomEvent<T>(type, { detail, bubbles: true, composed: true, cancelable }));
}

/** A press, with the Shift key a click or key press carried. */
export const firePress = (el: HTMLElement, e: Event) =>
  fire<LookPressDetail>(el, 'look-press', { shiftKey: (e as MouseEvent).shiftKey ?? false });

interface LookEventMap {
  'look-press': CustomEvent<LookPressDetail>;
  'look-view': CustomEvent<LookViewDetail>;
  'look-power': CustomEvent<LookPowerDetail>;
  'look-gap-move': CustomEvent<LookGapMoveDetail>;
  'look-edit': CustomEvent<LookEditDetail>;
}

declare global {
  interface HTMLElementEventMap extends LookEventMap {}
  interface DocumentEventMap extends LookEventMap {}
}
