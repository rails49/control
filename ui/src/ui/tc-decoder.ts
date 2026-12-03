/**
 * A locomotive's decoder in the car editor (ui/STOCK.md, #1481, #1537): up
 * to which speed its speed curve is measured and from how many passes, and
 * the field for the assumed top speed.
 *
 * The one concern of a decoder's record (GLOSSARY.md, **Decoder**): the stock
 * view reads no document, and this reads and writes the one it shows,
 * `GET` and `PUT /decoders/<addr>` (#1476). It reads the record when it is
 * shown, when the address changes, when the curve row's highest speed
 * measured, its top or its count of measurements changes, and after its own
 * save. While the record of a new address is being read it shows none.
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
   *  where `curves` has published none (`RunStatus.tops`). Read for its
   *  changes only. */
  @property({ attribute: false }) top: number | null = null;

  /** The curve row's highest speed measured for the address, mm/s on the
   *  track, `null` where there is no row or it gives none
   *  (`RunStatus.measured`). */
  @property({ attribute: false }) measured: number | null = null;

  /** How many measurements the curve row for the address says its curve was
   *  fitted from, `null` where there is no row or it gives no count
   *  (`RunStatus.counts`). Read for its changes only: the count shown is
   *  the record's. */
  @property({ attribute: false }) count: number | null = null;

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
    if (
      changed.has("addr") ||
      changed.has("top") ||
      changed.has("measured") ||
      changed.has("count")
    ) {
      void this.read();
    }
  }

  override render() {
    const trouble = this.unread ?? this.refused;
    return html`
      <div class="field">
        <span class="label">Measured</span>
        <p class="measured">${this.howFar()}</p>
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
          The top of the speed curve until a pass at full speed measures it. Never set it
          below the locomotive's real top speed. Takes effect when a railroad is next loaded.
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

  /** Up to which speed the curve is measured, the row's highest speed
   *  measured in whole km/h rounded down as the throttle's lever rounds it
   *  (`wholeKmh`), and from how many passes, the record's count. Not
   *  measured yet where the record has no measurement, the row gives no
   *  highest speed measured or the scale has not been said. */
  private howFar(): string {
    const count = this.record?.measurements.length ?? 0;
    if (count === 0 || this.measured === null || this.scale === null) return "Not measured yet";
    const passes = count === 1 ? "1 pass" : `${count} passes`;
    return `Up to ${wholeKmh(this.measured, this.scale)} km/h, ${passes}`;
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
