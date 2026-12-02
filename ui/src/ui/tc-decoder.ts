/**
 * A locomotive's decoder in the car editor (ui/STOCK.md, #1481): its top
 * speed, measured or assumed, how many measurements its speed curve was
 * fitted from, and the field for the assumed top speed.
 *
 * The one concern of a decoder's record (GLOSSARY.md, **Decoder**): the stock
 * view reads no document, and this reads and writes the one it shows,
 * `GET` and `PUT /decoders/<addr>` (#1476). It reads the record when it is
 * shown, when the address changes, when the curve row's top or its count of
 * measurements changes, and after its own save. While the record of a new
 * address is being read it shows none.
 *
 * It puts the assumed top speed at any power. The `curves` app reads the
 * records when a railroad is next loaded (#1478).
 */

import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { lookTheme } from "@rails49/look";

import { ASSUMED_TOP_KMH, wholeKmh } from "../model/curve.js";
import { SPEED_MAX_KMH, type Scale } from "../model/settings.js";
import { readDecoder, said, saveTopSpeed, type DecoderDoc } from "../model/store.js";
import { decoderStyles } from "./tc-decoder.styles.js";

/** What the field says of a top speed it will not send. */
const NOT_A_TOP_SPEED = `A top speed is a number of km/h above 0 and at most ${SPEED_MAX_KMH}.`;

@customElement("tc-decoder")
export class TcDecoder extends LitElement {
  static override styles = [lookTheme, decoderStyles];

  /** The decoder's address: the car's. */
  @property({ attribute: false }) addr = "";

  /** The curve row's top speed for the address, mm/s on the track, `null`
   *  where `curves` has published none (`RunStatus.tops`). */
  @property({ attribute: false }) top: number | null = null;

  /** How many measurements the curve row for the address says its curve was
   *  fitted from, `null` where there is no row or it gives no count
   *  (`RunStatus.measured`). Read for its changes only: the count shown is
   *  the record's. */
  @property({ attribute: false }) measured: number | null = null;

  /** The installation's scale, as the settings row says it, `null` while it
   *  has not been said. */
  @property({ attribute: false }) scale: Scale | null = null;

  /** The record as last read, `null` where the store has none. */
  @state() private record: DecoderDoc | null = null;

  /** What the store said where the record could not be read, `null` where it
   *  was. */
  @state() private unread: string | null = null;

  /** Why the last top speed typed was not put: the field's words or the
   *  store's, `null` where it was. */
  @state() private refused: string | null = null;

  /** How many reads have been asked: an answer to one that is not the last
   *  is dropped, as the address may have changed since. */
  private reads = 0;

  override willUpdate(changed: PropertyValues<this>): void {
    if (!changed.has("addr")) return;
    this.refused = null;
    this.record = null;
    this.unread = null;
  }

  override updated(changed: PropertyValues<this>): void {
    if (changed.has("addr") || changed.has("top") || changed.has("measured")) void this.read();
  }

  override render() {
    const count = this.record?.measurements.length ?? 0;
    const trouble = this.unread ?? this.refused;
    return html`
      <div class="field">
        <span class="label">Top speed</span>
        <p class="top">${this.topSpeed()}</p>
      </div>
      <div class="field">
        <span class="label">Measurements</span>
        <p class="count">
          ${
            count === 0
              ? "No measurements yet"
              : count === 1
                ? "1 measurement"
                : `${count} measurements`
          }
        </p>
      </div>
      <label class="field wide">
        <span class="label">Assumed top speed, km/h</span>
        <input
          class="top-speed"
          inputmode="decimal"
          placeholder=${String(ASSUMED_TOP_KMH)}
          .value=${this.assumed()}
          ?disabled=${this.unread !== null}
          @change=${this.committed}
        />
        ${trouble === null ? nothing : html`<span class="trouble">${trouble}</span>`}
        <span class="hint">
          Used until it is measured. Takes effect when a railroad is next loaded.
        </span>
      </label>
    `;
  }

  /** The record's assumed top speed as the field shows it, empty where it
   *  has none. */
  private assumed(): string {
    const topSpeed = this.record?.top_speed;
    return topSpeed === undefined ? "" : String(topSpeed);
  }

  /** The top speed in whole km/h, measured where the record has a
   *  measurement, the row a top and the scale is said, rounded down as the
   *  throttle's lever rounds it (`wholeKmh`); otherwise the record's assumed
   *  top speed, or `ASSUMED_TOP_KMH`. */
  private topSpeed(): string {
    const record = this.record;
    if (
      record !== null &&
      record.measurements.length > 0 &&
      this.top !== null &&
      this.scale !== null
    ) {
      return `${wholeKmh(this.top, this.scale)} km/h, measured`;
    }
    return `${record?.top_speed ?? ASSUMED_TOP_KMH} km/h, assumed`;
  }

  /** The field left, or Enter pressed in it: empty takes the assumed top
   *  speed off, a number above 0 and at most `SPEED_MAX_KMH` puts it, and
   *  anything else is refused with nothing sent. A refusal, the field's or
   *  the store's, puts the field back. */
  private async committed(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const typed = input.value.trim();
    const topSpeed = typed === "" ? null : Number(typed);
    const kept = this.assumed();
    if (topSpeed !== null && !(topSpeed > 0 && topSpeed <= SPEED_MAX_KMH)) {
      this.refused = NOT_A_TOP_SPEED;
      input.value = kept;
      return;
    }
    try {
      await saveTopSpeed(this.addr, topSpeed);
    } catch (failure) {
      this.refused = said(failure);
      input.value = kept;
      return;
    }
    this.refused = null;
    await this.read();
  }

  /** The record read again. */
  private async read(): Promise<void> {
    const asked = ++this.reads;
    try {
      const record = await readDecoder(this.addr);
      if (asked !== this.reads) return;
      this.record = record;
      this.unread = null;
    } catch (failure) {
      if (asked !== this.reads) return;
      this.record = null;
      this.unread = said(failure);
    }
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "tc-decoder": TcDecoder;
  }
}
