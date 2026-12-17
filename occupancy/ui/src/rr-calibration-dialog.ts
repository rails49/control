import { LitElement, html, css } from 'lit';
import { customElement, queryAll, query, state } from 'lit/decorators.js';
import type { WorldPoint } from '@rails49/r49';
import { lookTheme, type LookDialog } from '@rails49/look';
import '@shoelace-style/shoelace/dist/components/input/input.js';
import '@shoelace-style/shoelace/dist/components/button/button.js';
import type { SlInput } from '@shoelace-style/shoelace';

export interface CalibrationCommitDetail {
  /** In mm, from the layout's origin. */
  readonly world: WorldPoint;
}

/** Changes the wording only. */
export type CalibrationDialogMode = 'place' | 'edit';

const ORIGIN: WorldPoint = { x: 0, y: 0, z: 0 };

/** The order the fields are shown and read in. */
const AXES = ['x', 'y', 'z'] as const;
type Axis = (typeof AXES)[number];

/**
 * Asks for a reference point's world coordinate, in mm. It knows neither the
 * pixel nor the point: the editor keeps those. It has no properties and is
 * opened with {@link show}.
 *
 * @fires rr-calibration-commit - The user confirmed. Detail: {@link CalibrationCommitDetail}. Cancelling fires nothing.
 */
@customElement('rr-calibration-dialog')
export class RRCalibrationDialog extends LitElement {
  @state() private _mode: CalibrationDialogMode = 'place';
  /** The refusal shown under the fields, or null. */
  @state() private _error: string | null = null;

  @query('look-dialog') private _dialog!: LookDialog;
  /** In {@link AXES} order. */
  @queryAll('sl-input') private _fields!: NodeListOf<SlInput>;

  static styles = [
    lookTheme,
    css`
    .coordinates {
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 0.75rem 1rem;
      align-items: center;
    }

    .label {
      text-align: right;
      font-family: var(--sl-font-mono);
      color: var(--sl-color-neutral-600);
    }

    .hint {
      color: var(--sl-color-neutral-500);
      font-size: var(--sl-font-size-small);
      margin-bottom: 1rem;
    }

    .error {
      color: var(--sl-color-danger-600);
      font-size: var(--sl-font-size-small);
      margin-top: 0.75rem;
    }
  `,
  ];

  /** Opens the dialog with the fields at `world`, and resolves once they can be typed into. */
  public async show(
    world: WorldPoint = ORIGIN,
    options: { mode?: CalibrationDialogMode } = {}
  ): Promise<void> {
    this._mode = options.mode ?? 'place';
    this._error = null;
    await this.updateComplete;

    AXES.forEach((axis, i) => {
      this._fields[i].value = String(world[axis]);
    });

    // Not awaited: it resolves when the opening animation ends.
    void this._dialog.show();
    this._fields[0].focus();
  }

  public hide(): void {
    this._dialog?.hide();
  }

  /** Null where the field is blank or not a number. Blank is not 0: the origin is a real position. */
  private _read(input: SlInput): number | null {
    const text = input.value.trim();
    if (text === '') return null;
    const value = Number(text);
    return Number.isFinite(value) ? value : null;
  }

  private _onConfirm() {
    const world = {} as Record<Axis, number>;

    for (const [i, axis] of AXES.entries()) {
      const value = this._read(this._fields[i]);
      if (value === null) {
        this._error = `${axis} must be a number, in millimetres.`;
        return;
      }
      world[axis] = value;
    }

    this._error = null;
    this.hide();
    this.dispatchEvent(
      new CustomEvent<CalibrationCommitDetail>('rr-calibration-commit', {
        detail: { world },
        bubbles: true,
        composed: true,
      })
    );
  }

  private _onKeyDown(event: KeyboardEvent) {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    this._onConfirm();
  }

  render() {
    const verb = this._mode === 'edit' ? 'Edit' : 'Place';

    return html`
      <look-dialog label="${verb} calibration point" size="small">
        <div class="hint">
          Where is this pixel on the layout, in millimetres? The origin is arbitrary
          but must be the same for every point in this layout.
        </div>

        <div class="coordinates" @keydown=${this._onKeyDown}>
          ${AXES.map(axis => html`
            <div class="label">${axis}</div>
            <sl-input id="world-${axis}" type="text" inputmode="decimal"></sl-input>
          `)}
        </div>

        ${this._error ? html`<div class="error">${this._error}</div>` : ''}

        <sl-button id="calibration-cancel" slot="footer" @click=${() => this.hide()}>
          Cancel
        </sl-button>
        <sl-button id="calibration-confirm" slot="footer" variant="primary" @click=${this._onConfirm}>
          ${verb}
        </sl-button>
      </look-dialog>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'rr-calibration-dialog': RRCalibrationDialog;
  }

  interface HTMLElementEventMap {
    'rr-calibration-commit': CustomEvent<CalibrationCommitDetail>;
  }
}
