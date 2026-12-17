import { LitElement, html, css } from 'lit';
import { lookTheme } from '@rails49/look';
import type { TemplateResult } from 'lit';
import { customElement, query, state } from 'lit/decorators.js';
import '@shoelace-style/shoelace/dist/components/menu/menu.js';
import '@shoelace-style/shoelace/dist/components/menu-item/menu-item.js';
import type { SlMenuItem } from '@shoelace-style/shoelace';
import { clampToViewport } from './geometry.js';

/** One row. `id` is what a selection reports, and is never shown. */
export interface ContextMenuItem {
  readonly id: string;
  readonly label: string;
  /** A submenu, to any depth. A row with one is opened, never chosen. */
  readonly items?: readonly ContextMenuItem[];
}

export interface ContextMenuSelectDetail {
  readonly id: string;
}

/** In client pixels, where `Point` is in image pixels. */
export interface ScreenPoint {
  readonly x: number;
  readonly y: number;
}

/** The least gap between the menu and the window's edge. */
const VIEWPORT_MARGIN_PX = 4;

/**
 * The right-click menu. It shows rows and reports the one chosen, and does not
 * know what they act on (`docs/UI.md` § Right-click is a state branch, and the
 * menu knows nothing). It has no properties and is opened with {@link show}.
 *
 * @fires rr-context-menu-select - A row was chosen. Detail: {@link ContextMenuSelectDetail}. Dismissing fires nothing.
 */
@customElement('rr-context-menu')
export class RRContextMenu extends LitElement {
  @state() private _items: readonly ContextMenuItem[] = [];
  /** Null while closed. */
  @state() private _at: ScreenPoint | null = null;

  @query('sl-menu') private _menu!: HTMLElement | null;

  static styles = [
    lookTheme,
    css`
    :host {
      /* Fixed, so the menu is placed in the same frame the cursor was reported
         in — a client coordinate. The custom properties are written once the
         rows are measured; nothing else about the position is dynamic. */
      position: fixed;
      left: var(--menu-x, 0px);
      top: var(--menu-y, 0px);
      z-index: 10;
    }

    sl-menu {
      min-width: 12rem;
      box-shadow: var(--sl-shadow-large);
    }
  `,
  ];

  public get open(): boolean {
    return this._at !== null;
  }

  /** Opens the menu at `at`, and resolves once the rows are in the DOM. `items` holds at least one. */
  public async show(at: ScreenPoint, items: readonly ContextMenuItem[]): Promise<void> {
    this._items = items;
    this._at = at;
    this._listen(true);
    await this.updateComplete;
  }

  public hide(): void {
    if (!this._at) return;
    this._at = null;
    this._items = [];
    this._listen(false);
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    // Drops the document listeners, which would go on swallowing presses.
    this.hide();
  }

  /**
   * On the document, in the capture phase: a press outside the menu, or Escape,
   * closes it before the page under it hears the event.
   */
  private _listen(on: boolean): void {
    const method = on ? 'addEventListener' : 'removeEventListener';
    document[method]('pointerdown', this._onDocumentPointerDown, true);
    document[method]('keydown', this._onDocumentKeyDown, true);
  }

  private readonly _onDocumentPointerDown = (event: Event) => {
    // A press on the menu chooses a row. `composedPath` sees through the shadow boundary.
    if (event.composedPath().includes(this)) return;
    // Swallowed, or the viewer under the menu reads it as a click.
    event.stopPropagation();
    event.preventDefault();
    this.hide();
  };

  private readonly _onDocumentKeyDown = (event: Event) => {
    if (!(event instanceof KeyboardEvent) || event.key !== 'Escape') return;
    // Swallowed, or the editor acts on the same Escape. It could not ask whether
    // a menu is open: by then `hide()` has run.
    event.stopPropagation();
    this.hide();
  };

  /**
   * A nested menu's `sl-select` arrives here too. The check on `_at` keeps one
   * click to one selection.
   */
  private _onSelect(event: CustomEvent<{ item: SlMenuItem }>): void {
    if (!this._at) return;
    const id = event.detail.item?.value;
    this.hide();
    if (!id) return;
    this.dispatchEvent(
      new CustomEvent<ContextMenuSelectDetail>('rr-context-menu-select', {
        detail: { id },
        bubbles: true,
        composed: true,
      })
    );
  }

  /**
   * Places the menu inside the window. Its size is known only once the rows are
   * rendered, and the position goes to the style, since reactive state would
   * re-enter this update.
   */
  protected updated(): void {
    const at = this._at;
    if (!at || !this._menu) return;

    const { width, height } = this._menu.getBoundingClientRect();
    const placed = clampToViewport(
      at,
      { width, height },
      { width: window.innerWidth, height: window.innerHeight },
      VIEWPORT_MARGIN_PX
    );

    this.style.setProperty('--menu-x', `${placed.x}px`);
    this.style.setProperty('--menu-y', `${placed.y}px`);
  }

  /** A row with children has no `value`, so it can report no selection. `data-id` finds any row in a test. */
  private _renderItem(item: ContextMenuItem): TemplateResult {
    const children = item.items ?? [];
    if (children.length === 0) {
      return html`<sl-menu-item data-id=${item.id} value=${item.id}>${item.label}</sl-menu-item>`;
    }

    return html`<sl-menu-item data-id=${item.id}>
      ${item.label}
      <sl-menu slot="submenu">${children.map(child => this._renderItem(child))}</sl-menu>
    </sl-menu-item>`;
  }

  render() {
    if (!this._at) return html``;

    return html`
      <sl-menu @sl-select=${this._onSelect}>${this._items.map(item => this._renderItem(item))}</sl-menu>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'rr-context-menu': RRContextMenu;
  }

  interface HTMLElementEventMap {
    'rr-context-menu-select': CustomEvent<ContextMenuSelectDetail>;
  }
}
