import { css } from "lit";

import { fields } from "./shared.styles.js";

/**
 * A locomotive's decoder in the car editor (`tc-decoder`): its three fields
 * stand in the car editor's grid beside the address, the host adding no box
 * of its own, and are the stock view's fields (`fields`).
 */
export const decoderStyles = css`
  :host {
    display: contents;
  }

  ${fields}

  input {
    color: inherit;
    font: inherit;
    font-variant-numeric: tabular-nums;
  }

  p.top,
  p.count {
    margin: 0;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
  }
`;
