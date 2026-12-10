import { css } from "lit";

import { fields } from "./shared.styles.js";

/**
 * A decoder's status, its make and its buttons (`tc-decoder-setup`): it spans
 * the car editor's grid under the Measured field, and is the stock view's
 * field (`fields`). Its buttons are the car editor's.
 */
export const decoderSetupStyles = css`
  :host {
    display: block;
    grid-column: 1 / -1;
  }

  ${fields}

  .fields {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 14px 16px;
  }

  .actions {
    margin-top: 14px;
  }

  p.status,
  p.make {
    margin: 0;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
  }

  .buttons {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }

  .buttons button {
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

  .buttons button:disabled {
    color: var(--hint);
    cursor: not-allowed;
  }

  /* Why a control is dead, said where the control is. */
  .why {
    color: var(--hint);
    font-size: 12px;
  }

  .state,
  .detail,
  .same,
  ul.differs {
    margin: 0;
  }

  ul.differs {
    padding: 0;
    list-style: none;
    font-variant-numeric: tabular-nums;
  }
`;
