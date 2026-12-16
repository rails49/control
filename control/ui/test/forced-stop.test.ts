// @vitest-environment happy-dom

/**
 * The forced stop's overlay on its own (ui/THROTTLE.md, #1973): the reason it
 * is given in words, *Reset*, and what it does where nothing can be sent.
 * Where the throttle view shows it is `throttle.test.ts`'s.
 */

import { afterEach, describe, expect, it } from "vitest";

import type { ForcedStop } from "../src/model/panel.js";
import "../src/ui/tc-forced-stop.js";
import type { TcForcedStop } from "../src/ui/tc-forced-stop.js";
import { forcedStopStyles } from "../src/ui/tc-forced-stop.styles.js";

afterEach(() => {
  document.body.replaceChildren();
});

const FAR_SENSOR: ForcedStop = { reason: "far_sensor", at: "C2" };
const DARK = "the railroad is draining — switch it on to drive";

async function mounted(given: Partial<TcForcedStop> = {}): Promise<TcForcedStop> {
  const overlay = document.createElement("tc-forced-stop");
  Object.assign(overlay, { stop: FAR_SENSOR, ...given });
  document.body.append(overlay);
  await drawn(overlay);
  return overlay;
}

/** The overlay drawn, its button too, and the focus moved. */
async function drawn(overlay: TcForcedStop): Promise<void> {
  await overlay.updateComplete;
  await new Promise((done) => setTimeout(done));
}

function reset(overlay: TcForcedStop): HTMLElement & { disabled: boolean } {
  return overlay.renderRoot.querySelector("sl-button")!;
}

/** Whether *Reset* has the focus. */
function focused(overlay: TcForcedStop): boolean {
  return document.activeElement === overlay && overlay.shadowRoot!.activeElement === reset(overlay);
}

/** How many times *Reset* is heard pressed from here on. */
function presses(overlay: TcForcedStop): () => number {
  let count = 0;
  overlay.addEventListener("reset-wanted", () => (count += 1));
  return () => count;
}

describe("the forced stop's overlay", () => {
  it.each<[ForcedStop, string]>([
    [FAR_SENSOR, "Ran to the end of C2"],
    [{ reason: "occupied", at: "CE2" }, "CE2 is occupied"],
    [{ reason: "point", at: "17" }, "Point 17 is in the wrong position"],
    [{ reason: "turned", at: "C2" }, "The train was turned around while running"],
  ])("says why for %j", async (stop, words) => {
    const overlay = await mounted({ stop });
    expect(overlay.renderRoot.querySelector("h2")!.textContent).toBe("Forced stop");
    expect(overlay.renderRoot.querySelector(".reason")!.textContent).toBe(words);
  });

  it("draws Forced stop in capitals and the palette's red", () => {
    expect(forcedStopStyles.cssText).toMatch(
      /h2 \{[^}]*color: var\(--red\);[^}]*text-transform: uppercase;/,
    );
  });

  it("is an alert, and Reset has the focus as it appears", async () => {
    const overlay = await mounted();
    const alert = overlay.renderRoot.querySelector('[role="alert"]')!;
    expect(alert.textContent).toContain("Forced stop");
    expect(alert.textContent).toContain("Ran to the end of C2");
    expect(focused(overlay)).toBe(true);
  });

  it("asks for the reset once at each press", async () => {
    const overlay = await mounted();
    const pressed = presses(overlay);
    expect(reset(overlay).textContent!.trim()).toBe("Reset");
    reset(overlay).click();
    expect(pressed()).toBe(1);
  });

  it("is dead and says why where nothing can be sent", async () => {
    const overlay = await mounted({ refusal: DARK });
    const pressed = presses(overlay);
    expect(reset(overlay).disabled).toBe(true);
    expect(overlay.renderRoot.querySelector(".still")!.textContent).toBe(DARK);
    reset(overlay).click();
    expect(pressed()).toBe(0);
  });

  it("says nothing of it where something can", async () => {
    const overlay = await mounted();
    expect(reset(overlay).disabled).toBe(false);
    expect(overlay.renderRoot.querySelector(".still")).toBeNull();
  });

  /** A page that joins may hear of the stop before it hears of the power. */
  it("takes the focus once Reset can be pressed, where it could not at first", async () => {
    const overlay = await mounted({ refusal: DARK });
    expect(focused(overlay)).toBe(false);
    overlay.refusal = null;
    await drawn(overlay);
    expect(focused(overlay)).toBe(true);
  });

  it("takes the focus once, and not back from where a person moved it", async () => {
    const overlay = await mounted();
    reset(overlay).blur();
    overlay.stop = { ...FAR_SENSOR };
    await drawn(overlay);
    expect(focused(overlay)).toBe(false);
  });

  it("leaves the focus where it is until it may take it", async () => {
    const overlay = await mounted({ focusing: false });
    expect(focused(overlay)).toBe(false);
    overlay.focusing = true;
    await drawn(overlay);
    expect(focused(overlay)).toBe(true);
  });

  /** The key that held the brake as the stop came repeats on *Reset*, which
   *  now has the focus: it is no press of it. */
  it.each([
    [true, true],
    [false, false],
  ])("takes a key down with repeat %s as no press: %s", async (repeat, refused) => {
    const overlay = await mounted();
    const event = new KeyboardEvent("keydown", {
      key: "Enter",
      repeat,
      bubbles: true,
      cancelable: true,
    });
    reset(overlay).dispatchEvent(event);
    expect(event.defaultPrevented).toBe(refused);
  });
});
