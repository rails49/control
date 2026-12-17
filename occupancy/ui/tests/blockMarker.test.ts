import { describe, it, expect } from 'vitest';
import { render } from 'lit';
import { blockMarkerStyles, renderBlockBand, renderBlockLabel, renderPendingBlock } from '../src/blockMarker.js';
import type { BlockDrawing, BlockSymbolSize } from '../src/blockMarker.js';
import { HIGHLIGHT_CLASS } from '../src/highlight.js';

/** Render a lit SVGTemplateResult into a detached <svg> and return it. */
function renderSvg(template: ReturnType<typeof renderBlockLabel>): SVGElement {
  const container = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  render(template, container);
  return container;
}

const size: BlockSymbolSize = { strokePx: 2, dotPx: 12, labelPx: 40 };

/** Big enough that only a block placed at an edge is near one. */
const view = { x: 0, y: 0, width: 1920, height: 1080 };

const block: BlockDrawing = {
  name: 'c3',
  points: [
    { x: 100, y: 500 },
    { x: 200, y: 450 },
    { x: 300, y: 400 },
  ],
  label: 'c3: 412 mm',
  marked: false,
};

describe('blockMarkerStyles', () => {
  it('carries the block rules, so the host cannot render an unstyled one', () => {
    expect(blockMarkerStyles.cssText).toContain('.block');
  });
});

describe('renderBlockBand', () => {
  it('draws the block through its points', () => {
    const el = renderSvg(renderBlockBand(block, size));
    expect(el.querySelector('g.block')!.classList.contains('marked')).toBe(false);
    expect(el.querySelector('polyline')!.getAttribute('points')).toBe('100,500 200,450 300,400');
  });

  it('marks a block with no length', () => {
    const el = renderSvg(renderBlockBand({ ...block, marked: true }, size));
    expect(el.querySelector('g.block')!.classList.contains('marked')).toBe(true);
    expect(el.querySelector('polyline')!.getAttribute('stroke-dasharray')).toBe('12 6');
  });
});

describe('renderBlockLabel', () => {
  it('draws the text centred on a box wider than it', () => {
    const el = renderSvg(renderBlockLabel(block, size, view));
    const text = el.querySelector('text')!;
    expect(text.textContent).toBe('c3: 412 mm');
    expect(text.getAttribute('text-anchor')).toBe('middle');
    const box = el.querySelector('rect')!;
    expect(Number(box.getAttribute('width'))).toBeGreaterThan(240);
    expect(Number(box.getAttribute('x'))).toBeCloseTo(-Number(box.getAttribute('width')) / 2);
    expect(Number(box.getAttribute('y'))).toBeCloseTo(-Number(box.getAttribute('height')) / 2);
  });

  it('is red for a block with no length', () => {
    const el = renderSvg(renderBlockLabel({ ...block, marked: true }, size, view));
    expect(el.querySelector('g.block-label')!.classList.contains('marked')).toBe(true);
  });

  it('sits on the band, turned to it', () => {
    const points = [{ x: 500, y: 200 }, { x: 500, y: 800 }];
    const el = renderSvg(renderBlockLabel({ ...block, points }, size, view));
    expect(el.querySelector('g.block-label')!.getAttribute('transform')).toBe('translate(500, 500) rotate(-90)');
  });

  it('keeps its box inside the view', () => {
    const points = [{ x: 200, y: 5 }, { x: 800, y: 5 }];
    const el = renderSvg(renderBlockLabel({ ...block, points }, size, view));
    const height = Number(el.querySelector('rect')!.getAttribute('height'));
    expect(el.querySelector('g.block-label')!.getAttribute('transform')).toBe(`translate(500, ${height / 2}) rotate(0)`);
  });

  it('draws nothing for a block out of view', () => {
    const zoomed = { x: 1000, y: 0, width: 100, height: 100 };
    expect(renderSvg(renderBlockLabel(block, size, zoomed)).querySelector('.block-label')).toBeNull();
  });
});

describe('a block under a reveal (#1948)', () => {
  it('carries the highlight class on the band and on the label', () => {
    const lit = (highlighted?: boolean) =>
      [
        renderSvg(renderBlockBand(block, size, highlighted)),
        renderSvg(renderBlockLabel(block, size, view, highlighted)),
      ].map(el => el.querySelector('g')!.classList.contains(HIGHLIGHT_CLASS));
    expect(lit(true)).toEqual([true, true]);
    expect(lit()).toEqual([false, false]);
  });
});

describe('renderPendingBlock', () => {
  it('draws a dot at the first end', () => {
    const el = renderSvg(renderPendingBlock({ x: 100, y: 500 }, size));
    const dot = el.querySelector('g.block-pending circle')!;
    expect([dot.getAttribute('cx'), dot.getAttribute('cy')]).toEqual(['100', '500']);
  });
});
