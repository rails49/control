/**
 * A forced stop, laid over the throttle panel whose train it stopped
 * (GLOSSARY.md, **Forced stop**, ui/THROTTLE.md,
 * [#1973](https://github.com/rails49/rails49/issues/1973)): *FORCED STOP*, why,
 * and *Reset*. It is announced as an alert and *Reset* takes the focus.
 *
 * It is given what it says and reads no bus. `tc-throttle` shows it while
 * `state/forced_stops` lists the panel's train, and makes the panel behind it
 * inert. *Reset* is one event, `reset-wanted`, and the overlay stays until
 * the row no longer lists the train.
 */

import "@shoelace-style/shoelace/dist/components/button/button.js";
import type SlButton from "@shoelace-style/shoelace/dist/components/button/button.js";
import { LitElement, html, nothing } from "lit";
import { customElement, property, query } from "lit/decorators.js";

import type { ForcedStop, ForcedStopReason } from "../model/panel.js";
import { forcedStopStyles } from "./tc-forced-stop.styles.js";

/** Each reason as a person reads it, given the block or the point's
 *  address. */
const WHY: Record<ForcedStopReason, (at: string) => string> = {
  far_sensor: (at) => `Ran to the end of ${at}`,
  occupied: (at) => `${at} is occupied`,
  point: (at) => `Point ${at} is in the wrong position`,
  turned: () => "The train was turned around while running",
};

@customElement("tc-forced-stop")
export class TcForcedStop extends LitElement {
  static override styles = forcedStopStyles;

  /** Why the train was stopped, and the block or the point it was at. */
  @property({ attribute: false }) stop!: ForcedStop;

  /** Why nothing can be sent (`driveRefusal`), `null` where something can.
   *  *Reset* is dead while it is said. */
  @property() refusal: string | null = null;

  /** Whether *Reset* may take the focus. It does so once: as it appears, or
   *  when it first can. */
  @property({ attribute: false }) focusing = true;

  /** Whether *Reset* has taken the focus. */
  private focused = false;

  @query("sl-button") private button!: SlButton;

  override updated(): void {
    if (this.focused || !this.focusing || this.refusal !== null) return;
    this.focused = true;
    // No scroll: another panel may be under a finger.
    void this.button.updateComplete.then(() => this.button.focus({ preventScroll: true }));
  }

  override render() {
    const { reason, at } = this.stop;
    return html`<section role="alert">
      <h2>Forced stop</h2>
      <p class="reason">${WHY[reason](at)}</p>
      ${this.refusal === null ? nothing : html`<p class="still">${this.refusal}</p>`}
      <sl-button
        variant="primary"
        size="large"
        ?disabled=${this.refusal !== null}
        @keydown=${this.keyed}
        @click=${() => this.dispatchEvent(new CustomEvent("reset-wanted"))}
      >
        <span class="reset">Reset</span>
      </sl-button>
    </section>`;
  }

  /** A key held since before *Reset* took the focus, the brake's, repeats
   *  here: it is not a press of *Reset*. */
  private keyed(event: KeyboardEvent): void {
    if (event.repeat) event.preventDefault();
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "tc-forced-stop": TcForcedStop;
  }
}
