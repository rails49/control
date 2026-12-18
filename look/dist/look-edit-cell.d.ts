import { LitElement } from 'lit';
import '@shoelace-style/shoelace/dist/components/input/input.js';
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
export declare class LookEditCell extends LitElement {
    value: string;
    disabled: boolean;
    label: string;
    private typed;
    private reason;
    private input?;
    static styles: import("lit").CSSResult[];
    constructor();
    private open;
    private key;
    /** Raises the typed words; false if a listener refused them. */
    private raise;
    private close;
    render(): import("lit").TemplateResult<1>;
}
declare global {
    interface HTMLElementTagNameMap {
        'look-edit-cell': LookEditCell;
    }
}
