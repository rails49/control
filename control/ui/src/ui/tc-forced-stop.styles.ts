import { css } from "lit";

export const forcedStopStyles = css`
  :host {
    position: absolute;
    inset: 0;
    z-index: 2;
    box-sizing: border-box;
    display: grid;
    align-items: center;
    padding: 12px;
    background: color-mix(in srgb, var(--paper) 70%, transparent);
  }

  section {
    display: flex;
    flex-direction: column;
    gap: 20px;
    padding: 28px 16px 16px;
    border: 2px solid var(--red);
    border-radius: 16px;
    background: var(--paper);
    color: var(--ink);
    text-align: center;
  }

  h2 {
    margin: 0;
    color: var(--red);
    font-size: 40px;
    font-weight: 800;
    line-height: 1;
    text-transform: uppercase;
  }

  p {
    margin: 0;
    font-size: 20px;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }

  .still {
    padding: 12px 14px;
    border: 1px solid var(--wrong);
    border-radius: 12px;
    background: var(--wrong-body);
    font-size: 14px;
    font-weight: 650;
  }

  sl-button {
    touch-action: manipulation; /* no double-tap zoom */
  }

  .reset {
    display: block;
    padding: 12px 0;
    font-size: 24px;
    font-weight: 700;
  }
`;
