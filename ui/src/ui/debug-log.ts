// [DEBUG-1443m] Temporary, never merged: the canvas's touch events and the
// train menu, shown on the page when its address carries `?debug`, to find why
// a long press on an iPad sometimes opens no menu.

const ON =
  typeof location !== "undefined" && new URLSearchParams(location.search).has("debug");
const KEEP = 24;
const lines: string[] = [];
let board: HTMLPreElement | null = null;
let start = 0;

const RULES = `
  pre.debug-1443m {
    position: fixed;
    right: 4px;
    bottom: 4px;
    z-index: 100000;
    margin: 0;
    padding: 4px 6px;
    max-width: 60vw;
    font: 11px/1.3 ui-monospace, monospace;
    color: #fff;
    background: rgba(0, 0, 0, 0.7);
    pointer-events: none;
    white-space: pre;
  }
`;

/** One line on the board, with the milliseconds since the first. */
export function debugLog(line: string): void {
  if (!ON) return;
  if (board === null) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(RULES);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
    board = document.createElement("pre");
    board.className = "debug-1443m";
    document.body.append(board);
    start = performance.now();
  }
  const t = Math.round(performance.now() - start);
  lines.push(`${String(t).padStart(7)} ${line}`);
  if (lines.length > KEEP) lines.shift();
  board.textContent = lines.join("\n");
  console.log(`[DEBUG-1443m] ${line}`);
}

/** A pointer event in one line: type, pointer type, id, where. */
export function debugPointer(where: string, event: PointerEvent, extra = ""): void {
  if (!ON) return;
  const kind = event.pointerType.slice(0, 1);
  debugLog(
    `${where} ${event.type.replace("pointer", "p")} ${kind}${event.pointerId} ` +
      `(${Math.round(event.clientX)},${Math.round(event.clientY)}) ${extra}`,
  );
}

if (ON) debugLog("debug on: touch a train");
