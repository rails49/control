import { css } from "lit";

/**
 * A locomotive's decoder in the car editor (`tc-decoder`): its three fields
 * stand in the car editor's grid beside the address, the host adding no box
 * of its own, and read as the stock view's fields do (`tc-stock.styles.ts`):
 * the label small and upper-case, the field 44 px high, the hint and the
 * refusal under it.
 */
export const decoderStyles = css`
  :host {
    display: contents;
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
  }

  .wide {
    grid-column: 1 / -1;
  }

  .label {
    margin: 0;
    color: var(--hint);
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }

  p.top,
  p.count {
    margin: 0;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
  }

  input {
    width: 100%;
    box-sizing: border-box;
    height: 44px;
    padding: 0 12px;
    border: 1px solid var(--rule);
    border-radius: 10px;
    background: var(--paper);
    color: inherit;
    font: inherit;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
  }

  input:disabled {
    color: var(--hint);
    border-style: dashed;
    cursor: not-allowed;
  }

  .hint {
    margin: 0;
    color: var(--hint);
    font-size: 12.5px;
    line-height: 1.4;
  }

  .trouble {
    margin: 0;
    color: var(--wrong);
    font-size: 13px;
    font-weight: 600;
  }
`;
