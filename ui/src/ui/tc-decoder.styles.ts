import { css } from "lit";

import { fields, subheading } from "./shared.styles.js";

/**
 * A locomotive's Decoder section in the car editor (`tc-decoder`): its parts
 * stand in the car editor's section under its heading, the host adding no
 * box of its own, and are the stock view's fields (`fields`). The CV part's
 * subheading is its own.
 */
export const decoderStyles = css`
  :host {
    display: contents;
  }

  ${fields}

  ${subheading}

  p.trouble {
    margin: 0;
  }
`;
