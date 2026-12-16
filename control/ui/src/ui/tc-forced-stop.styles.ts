import { css } from "lit";

/**
 * The forced stop's overlay (`tc-forced-stop`): the whole of the throttle
 * panel it stands in, the panel behind dimmed by the page's colour laid over
 * it, and in the middle *FORCED STOP*, the reason and *Reset*, as wide as the
 * panel less a margin (ui/THROTTLE.md).
 */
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

  /* Why Reset is dead, as the driving controls say it. */
  .still {
    padding: 12px 14px;
    border: 1px solid var(--wrong);
    border-radius: 12px;
    background: var(--wrong-body);
    font-size: 14px;
    font-weight: 650;
  }

  sl-button {
    touch-action: manipulation; /* no double-tap zoom (#1443) */
  }

  /* The button grows with its words. */
  .reset {
    display: block;
    padding: 12px 0;
    font-size: 24px;
    font-weight: 700;
  }
`;
