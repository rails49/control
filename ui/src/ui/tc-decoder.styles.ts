import { css } from "lit";

import { fields } from "./shared.styles.js";

/**
 * A locomotive's decoder in the car editor (`tc-decoder`): its field stands
 * in the car editor's grid beside the address, the host adding no box of its
 * own, and is the stock view's field (`fields`).
 */
export const decoderStyles = css`
  :host {
    display: contents;
  }

  ${fields}

  p.measured {
    margin: 0;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
  }
`;
