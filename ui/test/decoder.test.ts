// @vitest-environment happy-dom

/**
 * A locomotive's decoder in the car editor (ui/STOCK.md, #1481, #1537): up
 * to which speed it is measured and from how many passes, and the assumed
 * top speed a person sets, put with `PUT /decoders/<addr>`.
 *
 * A DOM test because it crosses the store's decoder route, the curve row and
 * the settings row on the bus, and the stock view the section stands in.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../src/ui/tc-app.js";
import type { DecoderDoc } from "../src/model/store.js";
import type { TcApp } from "../src/ui/tc-app.js";
import type { TcDecoder } from "../src/ui/tc-decoder.js";
import { mounted, serving, settled, stocking, type Answers } from "./support/shell.js";
import { brokering, DERIVES, loads, said, stored, unbrokered } from "./support/session.js";

let store: Answers;

beforeEach(() => {
  brokering();
  store = serving({
    drawings: ["toy"],
    read: stored,
    review: () => Promise.resolve(DERIVES),
    rosterOf: () => ({}),
    catalogue: {
      re460: {
        model: "re460",
        name: "Re 460",
        kind: "locomotive",
        length: 189,
        decoder: true,
      },
      coach: { model: "coach", name: "EW IV B", kind: "passenger", length: 300 },
    },
    documentOf: () => ({
      roster: "toy",
      cars: {
        "Re 460 001": { model: "re460", addr: "460" },
        "Re 460 002": { model: "re460" },
        "Re 460 003": { model: "re460", addr: "461" },
        "EW IV B 1": { model: "coach" },
      },
      trains: {},
    }),
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  unbrokered();
});

/** The settings row, saying the railroad is in N. */
const SETTINGS = "tc49/layout/state/settings";
const IN_N = {
  at: 1,
  point_gap: 0.5,
  speeds: { clear: 60, caution: 30 },
  throttle_silence: 5,
  sensor_silence: 3,
  arrival_allowance: 60,
  confirm_time: 0.3,
  clear_hold: 1,
  short_blocks: false,
  without_sensors: false,
  scale: "N",
};

/** The speed curve row of the locomotive at `addr` (#1469). */
function curve(addr: string): string {
  return `tc49/curves/state/curve/${addr}`;
}

/** 120 km/h in N as mm/s, as `tc49.lib.settings.mm_per_s` gives it. */
const TOP_120 = 208.33333333333334;

/** A record with `count` measurements, whose fields the page does not read. */
function measured(count: number, topSpeed?: number): DecoderDoc {
  return {
    addr: "460",
    ...(topSpeed === undefined ? {} : { top_speed: topSpeed }),
    measurements: Array.from({ length: count }, () => ({})),
  };
}

/** The app with the toy railroad loaded, showing the car editor of the
 *  Re 460 at address 460. */
async function opened(): Promise<TcApp> {
  const shell = await mounted("stock");
  await loads(shell, "toy");
  await chosen(shell, "Re 460 001");
  return shell;
}

/** One car chosen in the Cars list, by the name its card shows. */
async function chosen(shell: TcApp, car: string): Promise<void> {
  const root = stocking(shell).renderRoot;
  root.querySelector<HTMLElement>('button.tab[data-tab="cars"]')!.click();
  await settled(shell);
  const cards = [...root.querySelectorAll<HTMLElement>("button.card.car")];
  cards.find((one) => one.querySelector(".name")!.textContent!.trim() === car)!.click();
  await settled(shell);
}

/** The car editor's decoder section, `null` where it shows none. */
function decoder(shell: TcApp): TcDecoder | null {
  return stocking(shell).renderRoot.querySelector("tc-decoder");
}

/** The words of one part of the decoder section. */
function text(shell: TcApp, selector: string): string | null {
  const found = decoder(shell)!.renderRoot.querySelector(selector);
  return found === null ? null : found.textContent!.trim();
}

/** Type into the assumed top speed's field and leave it. */
async function typed(shell: TcApp, value: string): Promise<void> {
  field(shell).value = value;
  field(shell).dispatchEvent(new Event("change"));
  await settled(shell);
}

/** What the section says under its field went wrong, `null` for nothing. */
function trouble(shell: TcApp): string | null {
  return text(shell, ".trouble");
}

/** The writes the store has been given to the decoder at 460. */
function puts(): unknown[] {
  return store.saved.filter((one) => one.path === "/decoders/460").map((one) => one.body);
}

/** The assumed top speed's field. */
function field(shell: TcApp): HTMLInputElement {
  return decoder(shell)!.renderRoot.querySelector<HTMLInputElement>("input.top-speed")!;
}

describe("the decoder section", () => {
  it("stands in the car editor of a locomotive with an address, and no other", async () => {
    const shell = await opened();
    expect(decoder(shell)).not.toBeNull();
    expect(decoder(shell)!.addr).toBe("460");

    await chosen(shell, "Re 460 002");
    expect(decoder(shell)).toBeNull();

    await chosen(shell, "EW IV B 1");
    expect(decoder(shell)).toBeNull();
  });

  it("shows a Measured line and no Top speed or Measurements line", async () => {
    const shell = await opened();

    const labels = [...decoder(shell)!.renderRoot.querySelectorAll(".label")].map((one) =>
      one.textContent!.trim(),
    );
    expect(labels).toEqual(["Measured", "Assumed top speed, km/h"]);
  });

  it("says not measured yet where the record has no measurement", async () => {
    store.decoders = { "460": measured(0, 120) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: TOP_120, measured: 100, measurements: 0 });

    expect(text(shell, ".measured")).toBe("Not measured yet");
  });

  it("says not measured yet where the store has no record", async () => {
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);

    expect(text(shell, ".measured")).toBe("Not measured yet");
    expect(field(shell).value).toBe("");
    expect(field(shell).placeholder).toBe("250");
  });

  it("says not measured yet where the row has no highest speed measured", async () => {
    store.decoders = { "460": measured(34) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: TOP_120, measurements: 34 });

    expect(text(shell, ".measured")).toBe("Not measured yet");
  });

  it("says not measured yet with no settings row", async () => {
    store.decoders = { "460": measured(34) };
    const shell = await opened();
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120, measurements: 34 });

    expect(text(shell, ".measured")).toBe("Not measured yet");
  });

  it("says up to the highest speed measured and 1 pass", async () => {
    store.decoders = { "460": measured(1) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120, measurements: 1 });

    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 1 pass");
  });

  it("says up to the highest speed measured and the record's count of passes", async () => {
    store.decoders = { "460": measured(34) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120, measurements: 34 });

    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 34 passes");
  });

  /** 208.3 mm/s in N is 119.98 km/h: the throttle's lever says 119. */
  it("rounds the highest speed measured down as the throttle's lever does", async () => {
    store.decoders = { "460": measured(2) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: 434, measured: 208.3, measurements: 2 });

    expect(text(shell, ".measured")).toBe("Up to 119 km/h, 2 passes");
  });

  it("says what the assumed top speed is for under its field", async () => {
    const shell = await opened();

    expect(text(shell, ".hint")!.replace(/\s+/g, " ")).toBe(
      "The top of the speed curve until a pass at full speed measures it. " +
        "Never set it below the locomotive's real top speed. " +
        "Takes effect when a railroad is next loaded.",
    );
  });
});

describe("the assumed top speed", () => {
  it("is put when the field is left", async () => {
    const shell = await opened();

    await typed(shell, "90");
    expect(puts()).toEqual([{ top_speed: 90 }]);
    expect(trouble(shell)).toBeNull();
  });

  it("is taken off by emptying the field", async () => {
    store.decoders = { "460": measured(0, 120) };
    const shell = await opened();

    await typed(shell, "");

    expect(puts()).toEqual([{ top_speed: null }]);
  });

  it("shows what the store has after the save", async () => {
    const shell = await opened();
    store.held = () => {
      store.decoders = { "460": measured(0, 90) };
      return null;
    };

    await typed(shell, "90");

    expect(field(shell).value).toBe("90");
  });

  it.each(["0", "501", "fast"])("refuses %s in the field's words, sends nothing and puts the field back", async (typing) => {
    store.decoders = { "460": measured(0, 120) };
    const shell = await opened();

    await typed(shell, typing);

    expect(puts()).toEqual([]);
    expect(trouble(shell)).toBe("A top speed is a number of km/h above 0 and at most 500.");
    expect(field(shell).value).toBe("120");
  });

  it("shows the store's refusal and puts the field back", async () => {
    store.decoders = { "460": measured(0, 120) };
    const shell = await opened();
    store.refuses = (path) =>
      path === "/decoders/460" ? { status: 400, error: "top_speed: too fast" } : null;

    await typed(shell, "90");

    expect(puts()).toEqual([]);
    expect(trouble(shell)).toBe("top_speed: too fast");
    expect(field(shell).value).toBe("120");
  });

  it("says nothing of a refusal for another locomotive", async () => {
    const shell = await opened();
    await typed(shell, "fast");

    await chosen(shell, "Re 460 003");

    expect(decoder(shell)!.addr).toBe("461");
    expect(trouble(shell)).toBeNull();
  });
});

describe("reading the record", () => {
  it("reads it again when a new curve row for the address arrives", async () => {
    store.decoders = { "460": measured(34) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120 });
    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 34 passes");

    store.decoders = { "460": measured(35) };
    await said(shell, curve("460"), { addr: "460", top: 400, measured: 200 });

    expect(text(shell, ".measured")).toBe("Up to 115 km/h, 35 passes");
  });

  /** A pass at a fraction below the highest measured: the row's top and
   *  highest speed measured stay and its count goes up. */
  it("reads it again when the row's count of measurements changes and nothing else", async () => {
    store.decoders = { "460": measured(34) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120, measurements: 34 });
    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 34 passes");

    store.decoders = { "460": measured(35) };
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120, measurements: 35 });

    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 35 passes");
  });

  /** A pass above the highest measured that the assumed top speed still
   *  lies above: the row's top stays, and its count is not given. */
  it("reads it again when the row's highest speed measured changes and nothing else", async () => {
    store.decoders = { "460": measured(1) };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: 434, measured: 100 });
    expect(text(shell, ".measured")).toBe("Up to 57 km/h, 1 pass");

    store.decoders = { "460": measured(2) };
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120 });

    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 2 passes");
  });

  it("shows nothing of the last locomotive's record while the next one's is read", async () => {
    store.decoders = { "460": measured(34, 120), "461": { ...measured(2), addr: "461" } };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), { addr: "460", top: 434, measured: TOP_120 });
    await said(shell, curve("461"), { addr: "461", top: 434, measured: TOP_120 });
    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 34 passes");
    expect(field(shell).value).toBe("120");
    const served = globalThis.fetch;
    let answer!: () => void;
    const held = new Promise<void>((resolve) => (answer = resolve));
    globalThis.fetch = ((path: string, init?: RequestInit) =>
      path === "/decoders/461"
        ? held.then(() => served(path, init))
        : served(path, init)) as typeof fetch;

    await chosen(shell, "Re 460 003");
    expect(text(shell, ".measured")).toBe("Not measured yet");
    expect(field(shell).value).toBe("");

    answer();
    await settled(shell);
    expect(text(shell, ".measured")).toBe("Up to 120 km/h, 2 passes");
  });

  it("shows the store's words and disables the field where the record cannot be read", async () => {
    store.intercepted = (path) =>
      path === "/decoders/460" ? { status: 502, statusText: "Bad Gateway" } : null;
    const shell = await opened();

    expect(trouble(shell)).toBe("GET /decoders/460 answered 502 Bad Gateway");
    expect(field(shell).disabled).toBe(true);
    expect(text(shell, ".measured")).toBe("Not measured yet");
  });
});
