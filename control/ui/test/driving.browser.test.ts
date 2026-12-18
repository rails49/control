/**
 * One train's driving controls in a real browser (ui/THROTTLE.md, #2114):
 * what needs layout, and what needs a browser's own events, where a click
 * follows the pointer coming up and a key held on a button presses it. The
 * frames and the rest are `throttle.test.ts`'s.
 */

import { afterEach, describe, expect, it } from "vitest";
import { commands, userEvent } from "vitest/browser";

import type { Cab } from "../src/model/throttle.js";
import "../src/ui/tc-driving.js";
import type { TcDriving, ThrottleWanted } from "../src/ui/tc-driving.js";

declare module "vitest/browser" {
  interface BrowserCommands {
    mouseDown: () => Promise<void>;
    mouseUp: () => Promise<void>;
    keyDown: (key: string) => Promise<void>;
    keyUp: (key: string) => Promise<void>;
  }
}

/** `goods`, standing, with six functions: more than a short panel shows. */
const CAB: Cab = {
  train: "goods",
  block: "a",
  holder: "t1",
  nose: null,
  aspect: null,
  tailAspect: null,
  photo: null,
  locomotive: true,
  addresses: ["3"],
  camera: false,
  ahead: [],
  functions: ["light", "horn", "bell", "smoke", "cab light", "coupler"].map((name) => ({
    name,
    mode: "latching",
    on: false,
  })),
  top: 120,
  maximum: null,
  assumed: false,
  speed: 0,
  limit: null,
  shunting: false,
  shuntingSpeed: null,
  joinRequest: null,
  stopped: null,
};

/** The panel's size, as the throttle view gives it. */
const sheet = new CSSStyleSheet();
document.adoptedStyleSheets = [sheet];

let frames: ThrottleWanted[] = [];
const heard = (event: Event) => frames.push((event as CustomEvent<ThrottleWanted>).detail);

/** The driving controls for `CAB`, live, in a panel `width` by `height` px. */
async function drawn(width = 390, height = 760): Promise<TcDriving> {
  sheet.replaceSync(`.panel { display: flex; flex-direction: column; width: ${width}px; height: ${height}px; }`);
  const panel = document.createElement("div");
  panel.className = "panel";
  const driving = document.createElement("tc-driving");
  driving.cab = CAB;
  driving.throttle = "t1";
  driving.power = "on";
  driving.linked = true;
  panel.append(driving);
  document.body.append(panel);
  document.addEventListener("throttle-wanted", heard);
  await driving.updateComplete;
  return driving;
}

afterEach(() => {
  document.removeEventListener("throttle-wanted", heard);
  document.body.replaceChildren();
  frames = [];
});

function one(driving: TcDriving, selector: string): HTMLElement {
  return driving.renderRoot.querySelector<HTMLElement>(selector)!;
}

/** The button under the slider. */
function under(driving: TcDriving): HTMLButtonElement {
  return one(driving, ".right button") as HTMLButtonElement;
}

async function speed(driving: TcDriving, kmh: number): Promise<void> {
  driving.cab = { ...driving.cab!, speed: kmh };
  await driving.updateComplete;
}

/** The slider raised to `kmh` by PageUp, 10 km/h a press. */
async function raised(driving: TcDriving, kmh: number): Promise<void> {
  one(driving, ".track").focus();
  for (let at = 0; at < kmh; at += 10) await userEvent.keyboard("{PageUp}");
  await driving.updateComplete;
}

/** How opaque an element is drawn: its opacity times its ancestors'. */
function opacity(element: Element): number {
  let product = 1;
  for (let at: Element | null = element; at !== null; ) {
    product *= Number(getComputedStyle(at).opacity);
    at = at.parentElement ?? ((at.getRootNode() as ShadowRoot).host ?? null);
  }
  return product;
}

describe("the stop and the button under the slider", () => {
  it.each([
    [360, 560],
    [360, 834],
    [440, 560],
    [440, 834],
  ])("are level and 64 px high in a panel %d px wide and %d px high", async (width, height) => {
    const driving = await drawn(width, height);
    for (const kmh of [0, 30]) {
      await speed(driving, kmh);
      const stop = one(driving, "button.stop").getBoundingClientRect();
      const other = under(driving).getBoundingClientRect();
      expect(under(driving).className).toBe(kmh === 0 ? "reverser" : "brake");
      expect(stop.height).toBe(64);
      expect(other.height).toBe(64);
      expect(stop.top).toBe(other.top);
      expect(stop.width).toBe(one(driving, ".left").getBoundingClientRect().width);
      expect(other.width).toBe(one(driving, ".track").getBoundingClientRect().width);
      expect(one(driving, ".functions").getBoundingClientRect().bottom).toBeLessThanOrEqual(stop.top);
    }
  });

  it("are each dimmed once over dead rails", async () => {
    const driving = await drawn();
    await speed(driving, 30);
    driving.power = "draining";
    await driving.updateComplete;
    expect(opacity(one(driving, "button.stop"))).toBeCloseTo(0.4);
    expect(opacity(under(driving))).toBeCloseTo(0.4);
  });
});

describe("the brake braked to a stand", () => {
  /** On the symbol, which the reverser's replaces, Chrome sends no click;
   *  on the button's edge it does. */
  it.each([
    ["on the symbol", undefined],
    ["on the edge", { x: 6, y: 6 }],
  ])("stays the brake until the pointer comes up, pressed %s, and the click that follows flips nothing", async (_, position) => {
    const driving = await drawn();
    await raised(driving, 30);
    await speed(driving, 30);
    frames = [];
    let clicks = 0;
    driving.renderRoot.addEventListener("click", () => (clicks += 1));

    await userEvent.hover(under(driving), position === undefined ? {} : { position });
    await commands.mouseDown();
    await speed(driving, 12);
    await speed(driving, 0);
    expect(under(driving).className).toBe("brake");
    expect(one(driving, ".track").getAttribute("aria-valuenow")).toBe("0");
    await commands.mouseUp();
    await driving.updateComplete;
    expect(clicks).toBe(position === undefined ? 0 : 1);

    expect(under(driving).className).toBe("reverser");
    expect(under(driving).getAttribute("aria-label")).toBe("Forward: press for Reverse");
    expect(frames.map(({ speed, braking }) => ({ speed, braking }))).toEqual([
      { speed: 30, braking: true },
      { speed: 0, braking: false },
    ]);

    await userEvent.click(under(driving));
    await driving.updateComplete;
    expect(under(driving).getAttribute("aria-label")).toBe("Reverse: press for Forward");
    expect(frames).toHaveLength(2);
  });

  it.each(["Enter", "Space"])("stays the brake until the key %s comes up, which flips nothing", async (key) => {
    const driving = await drawn();
    await speed(driving, 30);
    frames = [];
    under(driving).focus();

    await commands.keyDown(key);
    await speed(driving, 0);
    expect(under(driving).className).toBe("brake");
    await commands.keyUp(key);
    await driving.updateComplete;

    expect(under(driving).className).toBe("reverser");
    expect(under(driving).getAttribute("aria-label")).toBe("Forward: press for Reverse");
    expect(frames.map(({ speed, braking }) => ({ speed, braking }))).toEqual([
      { speed: 0, braking: true },
      { speed: 0, braking: false },
    ]);

    await commands.keyDown(key);
    await commands.keyUp(key);
    await driving.updateComplete;
    expect(under(driving).getAttribute("aria-label")).toBe("Reverse: press for Forward");
  });
});
