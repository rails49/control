/**
 * A decoder's status, its make and the presses that set, reset and read it,
 * in a locomotive's decoder section (ui/STOCK.md, rails49/.github#116).
 *
 * It reads no document and no bus: `tc-decoder` hands it the record, and the
 * stock view the curve row's estimate, the setup row and the makes. A press
 * goes up as a `decoder-wanted` event, which the app hands to
 * `Session.pressDecoder`.
 */

import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { live } from "lit/directives/live.js";
import { lookTheme } from "@rails49/look";

import {
  BUSY,
  decoderStatus,
  differing,
  listed,
  MAKE_HINT,
  MAKES_UNSAID,
  NO_DIFFERENCE,
  NO_MAKE,
  notRunning,
  outcome,
  RECOGNISE,
  speedsLine,
  standing,
  STATUS_ADVICE,
  STATUS_WORDS,
  type ListedMake,
  type SetupRow,
} from "../model/decoder-setup.js";
import type { Scale } from "../model/settings.js";
import { MAX_SPEED } from "../model/stock.js";
import type { DecoderDoc } from "../model/store.js";
import type { DecoderAction } from "../model/trace.js";
import { decoderSetupStyles } from "./tc-decoder-setup.styles.js";

/** The detail of a `decoder-wanted` event: the press `Session.pressDecoder`
 *  publishes. `make` is left out where none goes with it. */
export interface DecoderWanted {
  addr: string;
  action: DecoderAction;
  make?: string;
}

@customElement("tc-decoder-setup")
export class TcDecoderSetup extends LitElement {
  static override styles = [lookTheme, decoderSetupStyles];

  /** The decoder's address. */
  @property({ attribute: false }) addr = "";

  /** The record as `tc-decoder` last read it, `null` where the store has
   *  none. */
  @property({ attribute: false }) record: DecoderDoc | null = null;

  /** The curve row's estimated top speed for the address, mm/s. */
  @property({ attribute: false }) estimated: number | null = null;

  /** The car's maximum speed in scale km/h. */
  @property({ attribute: false }) maxSpeed = MAX_SPEED;

  @property({ attribute: false }) scale: Scale | null = null;

  /** Whether `curves` publishes a curve row for the address. It publishes
   *  one for every addressed locomotive car of the railroad it runs, and
   *  drops a `decoder_wanted` for any other address. */
  @property({ attribute: false }) hasCurve = false;

  /** The setup row of the address. */
  @property({ attribute: false }) setup: SetupRow | null = null;

  /** The makes row's list. */
  @property({ attribute: false }) makes: readonly ListedMake[] | null = null;

  /** Whether any decoder's action runs (`RunStatus.settingUp`). */
  @property({ attribute: false }) busy = false;

  /** The `make` chosen for the next setup, `""` for Recognise it. It stays
   *  until another address is shown. */
  @state() private picked = "";

  override willUpdate(changed: PropertyValues<this>): void {
    if (changed.has("addr")) this.picked = "";
  }

  override render() {
    const set = this.record?.cvs !== undefined;
    const status = decoderStatus(this.record, this.estimated, this.maxSpeed, this.scale);
    const advice = STATUS_ADVICE[status];
    const why = !this.hasCurve ? notRunning(this.addr) : this.busy ? BUSY : null;
    const dead = why !== null;
    return html`
      <div class="fields">
        <div class="field">
          <span class="label">Decoder</span>
          <p class="status">${STATUS_WORDS[status]}</p>
          <p class="hint speeds">${speedsLine(this.estimated, this.maxSpeed, this.scale)}</p>
          ${advice === null ? nothing : html`<p class="hint advice">${advice}</p>`}
        </div>
        <div class="field">
          <span class="label">Make</span>
          <p class="make">${this.make()}</p>
        </div>
        <label class="field">
          <span class="label">Make at the next setup</span>
          <select
            class="next-make"
            .value=${live(this.picked)}
            @change=${(event: Event) => {
              this.picked = (event.target as HTMLSelectElement).value;
            }}
          >
            <option value="" ?selected=${this.picked === ""}>${RECOGNISE}</option>
            ${(this.makes ?? []).map(
              ({ make, name }) =>
                html`<option value=${make} ?selected=${this.picked === make}>${name}</option>`,
            )}
          </select>
          <p class="hint">${this.makes === null ? MAKES_UNSAID : MAKE_HINT}</p>
        </label>
      </div>
      <div class="field actions">
        <div class="buttons">
          <button
            class="set-decoder"
            ?disabled=${dead}
            @click=${() => this.pressed(set ? "adjust" : "setup")}
          >
            Set decoder
          </button>
          ${set
            ? html`<button
                  class="reset-decoder"
                  ?disabled=${dead}
                  @click=${() => this.pressed("setup")}
                >
                  Reset decoder
                </button>
                <button class="read-decoder" ?disabled=${dead} @click=${() => this.pressed("read")}>
                  Read decoder
                </button>`
            : nothing}
          ${why === null ? nothing : html`<span class="why">${why}</span>`}
        </div>
        <p class="hint where">${standing(set)}</p>
        ${this.row()}
      </div>
    `;
  }

  /** The record's make by the name the makes row gives it, else as the
   *  record writes it; `NO_MAKE` where the record has none. */
  private make(): string {
    const make = this.record?.make;
    if (make === undefined) return NO_MAKE;
    return listed(this.makes, make)?.name ?? make;
  }

  /** What `curves` last said of an action on this decoder. */
  private row() {
    const setup = this.setup;
    if (setup === null) return nothing;
    const { detail, differs } = setup;
    return html`
      <p class="state ${setup.state === "failed" ? "trouble" : ""}">${outcome(setup)}</p>
      ${detail === null ? nothing : html`<p class="detail">${detail}</p>`}
      ${differs === null
        ? nothing
        : differs.length === 0
          ? html`<p class="same">${NO_DIFFERENCE}</p>`
          : html`<ul class="differs">
              ${differs.map((one) => html`<li>${differing(one)}</li>`)}
            </ul>`}
    `;
  }

  /** A button pressed: the press sent up, the make chosen with a setup. */
  private pressed(action: DecoderAction): void {
    const detail: DecoderWanted =
      action === "setup" && this.picked !== ""
        ? { addr: this.addr, action, make: this.picked }
        : { addr: this.addr, action };
    this.dispatchEvent(
      new CustomEvent<DecoderWanted>("decoder-wanted", { detail, bubbles: true, composed: true }),
    );
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "tc-decoder-setup": TcDecoderSetup;
  }
}
