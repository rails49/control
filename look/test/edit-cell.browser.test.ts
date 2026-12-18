import { page, userEvent } from 'vitest/browser';
import { afterEach, describe, expect, it } from 'vitest';
import '../dist/look.css';
import '../src/index.ts';
import type { LookEditCell, LookEditDetail } from '../src/index.ts';

async function mount(value: string) {
  document.body.innerHTML = `<look-edit-cell value="${value}"></look-edit-cell><button>elsewhere</button>`;
  const cell = document.querySelector('look-edit-cell') as LookEditCell;
  await cell.updateComplete;
  return cell;
}

const input = (cell: LookEditCell) => cell.shadowRoot!.querySelector('sl-input');

/** The element that has the focus, through shadow roots. */
function focused() {
  let el = document.activeElement;
  while (el?.shadowRoot?.activeElement) el = el.shadowRoot.activeElement;
  return el;
}

async function open(cell: LookEditCell) {
  await userEvent.click(cell);
  await cell.updateComplete;
  await input(cell)!.updateComplete;
}

/** The words of each `look-edit` the cell raises; `refuse` answers each one. */
function listen(cell: LookEditCell, refuse?: (words: string) => string | false) {
  const raised: string[] = [];
  cell.addEventListener('look-edit', (e: CustomEvent<LookEditDetail>) => {
    raised.push(e.detail.words);
    const reason = refuse?.(e.detail.words);
    if (reason === false || reason === undefined) return;
    e.preventDefault();
    e.detail.reason = reason;
  });
  return raised;
}

async function type(cell: LookEditCell, words: string) {
  await userEvent.fill(input(cell)!.shadowRoot!.querySelector('input')!, words);
  await cell.updateComplete;
}

const leave = {
  Enter: () => userEvent.keyboard('{Enter}'),
  Tab: () => userEvent.keyboard('{Tab}'),
  blur: () => userEvent.click(document.querySelector('button')!),
};

afterEach(() => {
  document.body.innerHTML = '';
});

describe('look-edit-cell', () => {
  it('opens on a click as an input holding the shown string, with the focus', async () => {
    const cell = await mount('06:15');
    expect(input(cell)).toBeNull();
    expect(cell.shadowRoot!.textContent).toContain('06:15');
    await open(cell);
    expect(input(cell)!.value).toBe('06:15');
    expect(focused()?.tagName).toBe('INPUT');
  });

  it.each(Object.keys(leave) as (keyof typeof leave)[])('raises the typed words on %s and closes', async (how) => {
    const cell = await mount('06:15');
    const raised = listen(cell);
    await open(cell);
    await type(cell, '07:30');
    await leave[how]();
    await cell.updateComplete;
    expect(raised).toEqual(['07:30']);
    expect(input(cell)).toBeNull();
  });

  it('puts the shown string back on Escape and raises nothing', async () => {
    const cell = await mount('06:15');
    const raised = listen(cell);
    await open(cell);
    await type(cell, '07:30');
    await userEvent.keyboard('{Escape}');
    await cell.updateComplete;
    await leave.blur();
    expect(raised).toEqual([]);
    expect(input(cell)).toBeNull();
    expect(cell.shadowRoot!.textContent).toContain('06:15');
  });

  it('raises nothing for unchanged words and closes', async () => {
    const cell = await mount('06:15');
    const raised = listen(cell);
    await open(cell);
    await userEvent.keyboard('{Enter}');
    await cell.updateComplete;
    expect(raised).toEqual([]);
    expect(input(cell)).toBeNull();
  });

  describe('refused', () => {
    const early = (words: string) => words < '06:00' && 'before the start 06:00';

    it.each(Object.keys(leave) as (keyof typeof leave)[])(
      'stays open with the typed words and the reason after %s',
      async (how) => {
        const cell = await mount('06:15');
        const raised = listen(cell, early);
        await open(cell);
        await type(cell, '05:30');
        await leave[how]();
        await cell.updateComplete;
        expect(raised).toEqual(['05:30']);
        expect(input(cell)!.value).toBe('05:30');
        expect(cell.shadowRoot!.textContent).toContain('before the start 06:00');
      },
    );

    it('keeps the focus after Enter', async () => {
      const cell = await mount('06:15');
      listen(cell, early);
      await open(cell);
      await type(cell, '05:30');
      await userEvent.keyboard('{Enter}');
      await cell.updateComplete;
      expect(focused()?.tagName).toBe('INPUT');
    });

    it('shows no reason where the listener hands none', async () => {
      const cell = await mount('06:15');
      listen(cell, () => '');
      await open(cell);
      await type(cell, '7:3');
      await userEvent.keyboard('{Enter}');
      await cell.updateComplete;
      expect(input(cell)!.value).toBe('7:3');
      expect(cell.shadowRoot!.querySelector('.reason')).toBeNull();
    });

    it('keeps the reason until words are taken', async () => {
      const cell = await mount('06:15');
      const raised = listen(cell, early);
      await open(cell);
      await type(cell, '05:30');
      await userEvent.keyboard('{Enter}');
      await type(cell, '05:45');
      await cell.updateComplete;
      expect(cell.shadowRoot!.textContent).toContain('before the start 06:00');
      await type(cell, '07:30');
      await userEvent.keyboard('{Enter}');
      await cell.updateComplete;
      expect(raised).toEqual(['05:30', '07:30']);
      expect(input(cell)).toBeNull();
      expect(cell.shadowRoot!.textContent).not.toContain('before the start');
    });

    it('drops the reason on Escape', async () => {
      const cell = await mount('06:15');
      listen(cell, early);
      await open(cell);
      await type(cell, '05:30');
      await userEvent.keyboard('{Enter}');
      await userEvent.keyboard('{Escape}');
      await cell.updateComplete;
      expect(cell.shadowRoot!.textContent).not.toContain('before the start');
      await open(cell);
      expect(cell.shadowRoot!.textContent).not.toContain('before the start');
    });
  });

  it('keeps the typed words when handed a new string while open, and shows it once closed', async () => {
    const cell = await mount('06:15');
    await open(cell);
    await type(cell, '07:30');
    cell.value = '06:20';
    await cell.updateComplete;
    expect(input(cell)!.value).toBe('07:30');
    await userEvent.keyboard('{Escape}');
    await cell.updateComplete;
    expect(cell.shadowRoot!.textContent).toContain('06:20');
    cell.value = '06:25';
    await cell.updateComplete;
    expect(cell.shadowRoot!.textContent).toContain('06:25');
  });

  it('types in 16px text, so Safari does not zoom the page into it', async () => {
    const cell = await mount('06:15');
    await open(cell);
    expect(getComputedStyle(focused()!).fontSize).toBe('16px');
  });

  it('names its input with its label for a screen reader', async () => {
    const cell = await mount('06:15');
    cell.label = 'Time';
    await open(cell);
    expect(page.getByRole('textbox', { name: 'Time' }).element()).toBe(focused());
  });

  it('does not open on a click while disabled', async () => {
    const cell = await mount('06:15');
    cell.disabled = true;
    await cell.updateComplete;
    await userEvent.click(cell);
    await cell.updateComplete;
    expect(input(cell)).toBeNull();
  });
});
