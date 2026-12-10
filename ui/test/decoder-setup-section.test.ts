// @vitest-environment happy-dom

/**
 * A decoder's status, its make and the presses that set, reset and read it,
 * in a locomotive's decoder section of the car editor (ui/STOCK.md,
 * rails49/.github#116).
 *
 * A DOM test because it crosses the store's decoder route, the curve row,
 * the setup and makes rows and the settings row on the bus, and the press
 * leaves the stock view as an event the app publishes on the session.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "../src/ui/tc-app.js";
import {
  MAKE_HINT,
  MAKES_UNSAID,
  STATUS_ADVICE,
  standing,
} from "../src/model/decoder-setup.js";
import type { DecoderDoc } from "../src/model/store.js";
import { Broker } from "./support/broker.js";
import type { TcApp } from "../src/ui/tc-app.js";
import type { TcDecoder } from "../src/ui/tc-decoder.js";
import type { TcDecoderSetup } from "../src/ui/tc-decoder-setup.js";
import { mounted, serving, settled, stocking, type Answers } from "./support/shell.js";
import {
  brokering,
  DERIVES,
  loads,
  said,
  stored,
  unbrokered,
  written,
} from "./support/session.js";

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
        max_speed: 75,
      },
      coach: { model: "coach", name: "EW IV B", kind: "passenger", length: 300 },
    },
    documentOf: () => ({
      roster: "toy",
      cars: {
        "Re 460 001": { model: "re460", addr: "460" },
        "Re 460 002": { model: "re460" },
        "Re 460 003": { model: "re460", addr: "461", max_speed: 160 },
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

const SET: DecoderDoc = {
  addr: "460",
  make: "lenz-silver-plus-mini",
  cvs: { "5": 84 },
  set_at: "2026-12-01T19:02:11Z",
  measurements: [],
};
const UNSET: DecoderDoc = { addr: "460", measurements: [] };

/** The curve row of `460`, with the estimate `estimated` in mm/s, or with
 *  none. */
function CURVE(estimated?: number): Record<string, unknown> {
  return {
    addr: "460",
    top: 434,
    measured: 100,
    measurements: 7,
    ...(estimated === undefined ? {} : { estimated }),
  };
}

const MAKES = {
  makes: [
    { make: "esu-lokpilot-5-micro-dcc", name: "ESU LokPilot 5 micro DCC", never: [{ cv: 8 }] },
    { make: "lenz-silver-plus-mini", name: "Lenz Silver+ mini", never: [{ cv: 8 }] },
    { make: "nmra", name: "NMRA standard CVs", never: [{ cv: 8 }] },
  ],
};

const DECODER_WANTED = "tc49/curves/decoder_wanted";

function curve(addr: string): string {
  return `tc49/curves/state/curve/${addr}`;
}

function setup(addr: string): string {
  return `tc49/curves/state/setup/${addr}`;
}

const MAKES_ROW = "tc49/curves/state/makes";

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

/** The decoder section's setup part, `null` where it shows none. */
function part(shell: TcApp): TcDecoderSetup | null {
  const decoder = stocking(shell).renderRoot.querySelector<TcDecoder>("tc-decoder");
  return decoder?.renderRoot.querySelector("tc-decoder-setup") ?? null;
}

function found<T extends Element>(shell: TcApp, selector: string): T | null {
  return part(shell)!.renderRoot.querySelector<T>(selector);
}

/** The words of one element of the part, `null` where it shows none. */
function text(shell: TcApp, selector: string): string | null {
  return found(shell, selector)?.textContent!.trim() ?? null;
}

function texts(shell: TcApp, selector: string): string[] {
  return [...part(shell)!.renderRoot.querySelectorAll(selector)].map((one) =>
    one.textContent!.trim(),
  );
}

function buttons(shell: TcApp): HTMLButtonElement[] {
  return [...part(shell)!.renderRoot.querySelectorAll<HTMLButtonElement>("button")];
}

async function pressed(shell: TcApp, button: string): Promise<void> {
  found<HTMLButtonElement>(shell, `button.${button}`)!.click();
  await settled(shell);
}

/** A make chosen for the next setup, as a person chooses it. */
async function picked(shell: TcApp, make: string): Promise<void> {
  const select = found<HTMLSelectElement>(shell, "select.next-make")!;
  select.value = make;
  select.dispatchEvent(new Event("change"));
  await settled(shell);
}

/** The decoder presses the page has published. */
function presses(): unknown[] {
  return (written() as { topic: string }[]).filter(({ topic }) => topic === DECODER_WANTED);
}

describe("the setup part", () => {
  it("stands in the decoder section once the record is read", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    expect(part(shell)).not.toBeNull();
  });

  it("stands there where the store has no record", async () => {
    const shell = await opened();
    expect(part(shell)).not.toBeNull();
  });

  it("is not there where the record cannot be read", async () => {
    store.intercepted = (path) =>
      path === "/decoders/460" ? { status: 502, statusText: "Bad Gateway" } : null;
    const shell = await opened();
    expect(stocking(shell).renderRoot.querySelector("tc-decoder")).not.toBeNull();
    expect(part(shell)).toBeNull();
  });

  it("is not there while the next locomotive's record is read", async () => {
    store.decoders = { "460": SET, "461": { ...SET, addr: "461" } };
    const shell = await opened();
    const served = globalThis.fetch;
    let answer!: () => void;
    const held = new Promise<void>((resolve) => (answer = resolve));
    globalThis.fetch = ((path: string, init?: RequestInit) =>
      path === "/decoders/461"
        ? held.then(() => served(path, init))
        : served(path, init)) as typeof fetch;

    await chosen(shell, "Re 460 003");
    expect(part(shell)).toBeNull();

    answer();
    await settled(shell);
    expect(part(shell)).not.toBeNull();
  });
});

describe("the status", () => {
  it("is not set with no record and no curve row", async () => {
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    expect(text(shell, ".status")).toBe("Not set");
    expect(text(shell, ".speeds")).toBe("Maximum speed 75 km/h.");
    expect(text(shell, ".advice")).toBeNull();
  });

  it("is not set with a record that has no CVs, and shows the estimate", async () => {
    store.decoders = { "460": UNSET };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), CURVE(250));
    expect(text(shell, ".status")).toBe("Not set");
    expect(text(shell, ".speeds")).toBe("Estimated top speed 144 km/h. Maximum speed 75 km/h.");
  });

  it("is set, not measured yet, with no estimate", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), CURVE());
    expect(text(shell, ".status")).toBe("Set, not measured yet");
    expect(text(shell, ".speeds")).toBe("Maximum speed 75 km/h.");
    expect(text(shell, ".advice")).toBe(STATUS_ADVICE["not-measured"]);
  });

  it("is set with an estimate within the band", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), CURVE(142));
    expect(text(shell, ".status")).toBe("Set");
    expect(text(shell, ".speeds")).toBe("Estimated top speed 81 km/h. Maximum speed 75 km/h.");
    expect(text(shell, ".advice")).toBeNull();
  });

  it("needs a setup with an estimate outside the band", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("460"), CURVE(250));
    expect(text(shell, ".status")).toBe("Needs Set decoder");
    expect(text(shell, ".advice")).toBe(STATUS_ADVICE["needs-set"]);
  });

  it("is set, not measured yet, with no settings row", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, curve("460"), CURVE(142));
    expect(text(shell, ".status")).toBe("Set, not measured yet");
  });

  it("is judged by the car's own maximum speed", async () => {
    store.decoders = { "461": { ...SET, addr: "461" } };
    const shell = await opened();
    await said(shell, SETTINGS, IN_N);
    await said(shell, curve("461"), { ...CURVE(250), addr: "461" });
    await chosen(shell, "Re 460 003");
    expect(text(shell, ".status")).toBe("Needs Set decoder");
    expect(text(shell, ".speeds")).toContain("Maximum speed 160 km/h");

    await said(shell, curve("461"), { ...CURVE(300), addr: "461" });
    expect(text(shell, ".status")).toBe("Set");
  });
});

describe("the make", () => {
  it("is the record's make, by name once the makes row has come", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    expect(text(shell, ".make")).toBe("lenz-silver-plus-mini");
    expect(texts(shell, "select.next-make option")).toEqual(["Recognise it"]);
    expect(text(shell, "label.field .hint")).toBe(MAKES_UNSAID);

    await said(shell, MAKES_ROW, MAKES);
    expect(text(shell, ".make")).toBe("Lenz Silver+ mini");
    expect(texts(shell, "select.next-make option")).toEqual([
      "Recognise it",
      "ESU LokPilot 5 micro DCC",
      "Lenz Silver+ mini",
      "NMRA standard CVs",
    ]);
    expect(text(shell, "label.field .hint")).toBe(MAKE_HINT);
  });

  it("is not recorded with no record", async () => {
    const shell = await opened();
    expect(text(shell, ".make")).toBe("Not recorded");
  });
});

describe("the presses", () => {
  it("asks a decoder that is not set for a setup", async () => {
    const shell = await opened();
    await said(shell, curve("460"), CURVE());
    expect(found(shell, "button.reset-decoder")).toBeNull();
    expect(found(shell, "button.read-decoder")).toBeNull();
    expect(text(shell, ".where")).toBe(standing(false));

    await pressed(shell, "set-decoder");
    expect(presses()).toEqual([
      { topic: DECODER_WANTED, payload: { addr: "460", action: "setup" } },
    ]);
  });

  it("sends the make chosen with a setup", async () => {
    const shell = await opened();
    await said(shell, MAKES_ROW, MAKES);
    await said(shell, curve("460"), CURVE());
    await picked(shell, "nmra");
    await pressed(shell, "set-decoder");
    expect(presses()).toEqual([
      { topic: DECODER_WANTED, payload: { addr: "460", action: "setup", make: "nmra" } },
    ]);
  });

  it("asks a decoder that is set for an adjustment, with no make", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, MAKES_ROW, MAKES);
    await said(shell, curve("460"), CURVE());
    await picked(shell, "nmra");
    expect(text(shell, ".where")).toBe(standing(true));

    await pressed(shell, "set-decoder");
    expect(presses()).toEqual([
      { topic: DECODER_WANTED, payload: { addr: "460", action: "adjust" } },
    ]);
  });

  it("asks for a setup again on Reset decoder, with the make chosen", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, MAKES_ROW, MAKES);
    await said(shell, curve("460"), CURVE());
    await pressed(shell, "reset-decoder");
    await picked(shell, "nmra");
    await pressed(shell, "reset-decoder");
    expect(presses()).toEqual([
      { topic: DECODER_WANTED, payload: { addr: "460", action: "setup" } },
      { topic: DECODER_WANTED, payload: { addr: "460", action: "setup", make: "nmra" } },
    ]);
  });

  it("asks for a read on Read decoder", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, curve("460"), CURVE());
    await pressed(shell, "read-decoder");
    expect(presses()).toEqual([
      { topic: DECODER_WANTED, payload: { addr: "460", action: "read" } },
    ]);
  });
});

describe("the buttons disabled", () => {
  it("where curves has no curve row for the address", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    expect(buttons(shell)).toHaveLength(3);
    expect(buttons(shell).every((one) => one.disabled)).toBe(true);
    expect(text(shell, ".why")).toBe("The running railroad has no locomotive at address 460.");
  });

  it("while any decoder's action runs", async () => {
    store.decoders = { "460": SET };
    const shell = await opened();
    await said(shell, curve("460"), CURVE());
    await said(shell, setup("461"), { addr: "461", action: "read", state: "running" });
    expect(buttons(shell).every((one) => one.disabled)).toBe(true);
    expect(text(shell, ".why")).toBe("A decoder action is running.");

    await said(shell, setup("461"), { addr: "461", action: "read", state: "done" });
    expect(buttons(shell).some((one) => one.disabled)).toBe(false);
    expect(found(shell, ".why")).toBeNull();
  });
});

describe("the setup row", () => {
  it("says a setup running", async () => {
    const shell = await opened();
    await said(shell, setup("460"), { addr: "460", action: "setup", state: "running" });
    expect(text(shell, ".state")).toBe("Setup on the programming track: running");
    expect(found(shell, ".state")!.classList.contains("trouble")).toBe(false);
    expect(found(shell, ".detail")).toBeNull();
  });

  it("says an adjustment done, and its detail", async () => {
    const shell = await opened();
    await said(shell, setup("460"), {
      addr: "460",
      action: "adjust",
      state: "done",
      detail: "CV 5 from 255 to 84",
    });
    expect(text(shell, ".state")).toBe("Adjustment on the main: done");
    expect(text(shell, ".detail")).toBe("CV 5 from 255 to 84");
  });

  it("says a setup failed, and why", async () => {
    const shell = await opened();
    await said(shell, setup("460"), {
      addr: "460",
      action: "setup",
      state: "failed",
      detail: "reading CV 29: no acknowledgement",
    });
    expect(text(shell, ".state.trouble")).toBe("Setup on the programming track: failed");
    expect(text(shell, ".detail")).toBe("reading CV 29: no acknowledgement");
  });

  it("lists the CVs a read found different", async () => {
    const shell = await opened();
    await said(shell, setup("460"), {
      addr: "460",
      action: "read",
      state: "done",
      differs: [
        { cv: 5, record: 84, read: 80 },
        { cv: 6, record: 43, read: 40 },
      ],
    });
    expect(text(shell, ".state")).toBe("Read on the programming track: done");
    expect(texts(shell, "ul.differs li")).toEqual([
      "CV 5: record 84, read 80",
      "CV 6: record 43, read 40",
    ]);
    expect(found(shell, ".same")).toBeNull();
  });

  it("says a read found no difference", async () => {
    const shell = await opened();
    await said(shell, setup("460"), { addr: "460", action: "read", state: "done", differs: [] });
    expect(text(shell, ".same")).toBe("No difference from the record.");
    expect(found(shell, "ul.differs")).toBeNull();
  });

  it("shows another address's row nowhere here", async () => {
    const shell = await opened();
    await said(shell, setup("461"), { addr: "461", action: "setup", state: "running" });
    expect(found(shell, ".state")).toBeNull();
  });

  it("goes when the row is cleared", async () => {
    const shell = await opened();
    await said(shell, setup("460"), { addr: "460", action: "setup", state: "running" });
    Broker.last!.saysRaw(setup("460"), "");
    await settled(shell);
    expect(found(shell, ".state")).toBeNull();
  });
});

describe("the record read again", () => {
  it("when an action ends done", async () => {
    store.decoders = { "460": UNSET };
    const shell = await opened();
    await said(shell, curve("460"), CURVE());
    expect(text(shell, ".status")).toBe("Not set");

    store.decoders = { "460": SET };
    await said(shell, setup("460"), { addr: "460", action: "setup", state: "done" });
    expect(text(shell, ".status")).toBe("Set, not measured yet");
    expect(text(shell, ".make")).toBe("lenz-silver-plus-mini");
    expect(found(shell, "button.reset-decoder")).not.toBeNull();
    expect(found(shell, "button.read-decoder")).not.toBeNull();
  });
});

describe("the make chosen", () => {
  it("stays after a failed setup, and goes when another car is chosen", async () => {
    const shell = await opened();
    await said(shell, MAKES_ROW, MAKES);
    await said(shell, curve("460"), CURVE());
    await picked(shell, "nmra");
    await pressed(shell, "set-decoder");
    await said(shell, setup("460"), { addr: "460", action: "setup", state: "failed" });
    expect(found<HTMLSelectElement>(shell, "select.next-make")!.value).toBe("nmra");

    await chosen(shell, "Re 460 003");
    expect(found<HTMLSelectElement>(shell, "select.next-make")!.value).toBe("");
  });
});
