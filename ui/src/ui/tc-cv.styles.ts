import { css } from "lit";

import { fields } from "./shared.styles.js";

/**
 * A locomotive's CV section in the car editor (`tc-cv`): it spans the car
 * editor's grid below the decoder section, and is the stock view's field
 * (`fields`). Its buttons are the car editor's.
 */
export const cvStyles = css`
  :host {
    display: block;
    grid-column: 1 / -1;
  }

  ${fields}

  .fields {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 14px 16px;
  }

  .presses {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  button.read,
  button.write {
    display: inline-flex;
    align-items: center;
    height: 44px;
    padding: 0 14px;
    border: 1px solid var(--rule);
    border-radius: 10px;
    background: var(--paper);
    font-size: 15px;
    font-weight: 600;
    cursor: pointer;
  }

  button:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  /* Why a control is dead, said where the control is. */
  .why {
    color: var(--hint);
    font-size: 12px;
  }

  p.answer {
    margin: 0;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
  }
`;
