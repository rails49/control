import { LitElement, css, html, nothing } from 'lit';
import { customElement, property, query, state } from 'lit/decorators.js';
import '@shoelace-style/shoelace/dist/components/input/input.js';
import type SlInput from '@shoelace-style/shoelace/dist/components/input/input.js';
import type { LookEditDetail } from './events.ts';
import { lookTheme } from './theme.ts';

/**
 * A cell that shows `value` and, on a click, becomes an `sl-input` holding
 * it, with the focus. `disabled`, a click does not open it. `label` names the
 * input for a screen reader and is not shown. The input's text is 16px:
 * Safari zooms the page into a field with smaller text when it takes the focus.
 *
 * Enter, Tab and blur raise a cancelable `look-edit` with the typed words,
 * unless they equal `value`; then it closes and raises nothing. Escape closes
 * it and raises nothing. A listener that cancels the event keeps the cell open
 * with the typed words and the `reason` it set shown under them, until the
 * next words it raises are not refused, or Escape. While open, a new `value`
 * does not replace the typed words.
 */
@customElement('look-edit-cell')
export class LookEditCell extends LitElement {
  @property() value = '';
  @property({ type: Boolean, reflect: true }) disabled = false;
  @property() label = '';

  @state() private typed: string | undefined;
  @state() private reason = '';

  @query('sl-input') private input?: SlInput;

  static override styles = [
    lookTheme,
    css`
      :host {
        display: block;
        min-height: 1lh;
        border-radius: var(--sl-border-radius-small);
        cursor: text;
      }

      :host(:not([disabled]):hover) {
        background: var(--sl-color-neutral-100);
      }

      :host([disabled]) {
        cursor: default;
      }

      sl-input {
        --sl-input-font-size-small: var(--sl-font-size-medium);
      }

      sl-input::part(form-control-label) {
        position: absolute;
        width: 1px;
        height: 1px;
        overflow: hidden;
        clip-path: inset(50%);
        white-space: nowrap;
      }

      .reason {
        margin-top: var(--sl-spacing-2x-small);
        color: var(--sl-color-danger-700);
        font-size: var(--sl-font-size-small);
      }
    `,
  ];

  constructor() {
    super();
    this.addEventListener('click', () => this.open());
  }

  private async open() {
    if (this.disabled || this.typed !== undefined) return;
    this.typed = this.value;
    await this.updateComplete;
    this.input?.focus();
  }

  private key(e: KeyboardEvent) {
    if (e.key === 'Enter') this.raise();
    // A refused Tab keeps the focus in the input.
    if (e.key === 'Tab' && !this.raise()) e.preventDefault();
    if (e.key === 'Escape') this.close();
  }

  /** Raises the typed words; false if a listener refused them. */
  private raise() {
    if (this.typed === undefined) return true;
    if (this.typed !== this.value) {
      const detail: LookEditDetail = { words: this.typed, reason: '' };
      const event = new CustomEvent('look-edit', { detail, bubbles: true, composed: true, cancelable: true });
      if (!this.dispatchEvent(event)) {
        this.reason = detail.reason;
        return false;
      }
    }
    this.close();
    return true;
  }

  private close() {
    this.typed = undefined;
    this.reason = '';
  }

  override render() {
    if (this.typed === undefined) return html`${this.value}`;
    return html`<sl-input
        size="small"
        label=${this.label}
        .value=${this.typed}
        @sl-input=${(e: Event) => (this.typed = (e.target as SlInput).value)}
        @sl-blur=${this.raise}
        @keydown=${this.key}
      ></sl-input
      >${this.reason ? html`<div class="reason">${this.reason}</div>` : nothing}`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'look-edit-cell': LookEditCell;
  }
}
