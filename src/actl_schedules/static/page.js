// The Schedules page: the switches and schedules of your assistant, with guarded on and off.
// The server enforces the owner, the confirmation, the typed name, the rate and the audit.
import { clear, h } from './dom.js';
import { button, errText } from './context.js';
import { clockOf, groups, headNote, hereZone, toggleBody } from './logic.js';
import { rowEl } from './rows.js';
import { confirmToggle, runsSheet } from './sheets.js';

const REDRAW_MS = 30_000; // "next in 40 min" moves on

const quiet = (text, testid, extra) =>
  h('div', { class: 'sc-empty', dataset: { testid } }, h('p', { class: 'muted', text }), extra);

/** The agents tagged by a schedule's run, as one text: when it changes the board is asked again. */
const tagged = (state) =>
  Object.values(state.fleet?.cards || {})
    .filter((c) => c.refs?.schedules)
    .map((c) => `${c.ref} ${c.refs.schedules}`)
    .sort()
    .join('\n');

class Page {
  constructor(ctx, el) {
    this.ctx = ctx;
    this.board = null;
    this.failed = null; // the error of the last load
    this.loadedAt = 0;
    this.seq = 0;
    this.selected = null;
    this.pending = new Set();
    this.note = h('p', { class: 'sc-asof muted', role: 'status', 'data-testid': 'sc-asof' });
    this.refresh = button(h, 'Refresh', () => this.load(true), {
      'data-testid': 'sc-refresh',
    });
    this.body = h('div', { class: 'sc-body' });
    this.head = h('div', { class: 'sc-head', hidden: true }, this.note, this.refresh);
    this.el = h('div', { class: 'sc', 'data-testid': 'schedules-page' }, this.head, this.body);
    el.append(this.el);
    this.timer = setInterval(() => this.draw(), REDRAW_MS);
    const { state } = ctx.sdk;
    this.offs = [
      state.subscribe(tagged, () => this.load()),
      state.subscribe(
        (s) => s.conn?.sse,
        (now, before) => now === 'open' && before === 'down' && this.load(),
      ),
      // names of agents arrive with the fleet
      state.subscribe(
        (s) => Object.keys(s.fleet?.cards || {}).length,
        () => this.draw(),
      ),
    ];
  }

  async load(fresh = false) {
    const seq = ++this.seq;
    this.refresh.disabled = true;
    if (!this.board) clear(this.body, quiet('Loading…', 'sc-loading'));
    let answer = null;
    let failed = null;
    try {
      answer = await this.ctx.board(fresh);
    } catch (error) {
      failed = error;
    }
    if (seq !== this.seq) return; // a newer load is under way
    this.refresh.disabled = false;
    this.failed = failed;
    if (answer) {
      this.board = answer;
      this.loadedAt = Date.now() / 1000;
    }
    this.draw();
  }

  draw() {
    const now = Date.now() / 1000;
    const { board } = this;
    // without a board there is Retry instead, and with no source a single quiet line
    this.head.hidden = !board || board.source === null;
    if (!board) {
      if (!this.failed) return;
      clear(this.body, quiet(errText(this.failed), 'sc-error', this.retry()));
      return;
    }
    if (board.source === null) {
      this.note.textContent = '';
      clear(this.body, quiet('Your assistant does not report schedules.', 'sc-nosource'));
      return;
    }
    this.note.textContent = headNote(board, now);
    this.zones = { here: hereZone(), fallback: board.timezone };
    const focused = document.activeElement?.closest?.('.sc-row')?.dataset.key;
    this.locked = board.can_switch
      ? ''
      : board.stale
        ? 'Your assistant cannot be reached right now'
        : 'your assistant does not offer switching';
    const found = groups(board);
    this.rows = found.flatMap((g) => g.rows);
    clear(
      this.body,
      this.failed &&
        h('p', {
          class: 'sc-warn',
          'data-testid': 'sc-reload-error',
          text: `Could not reload. Showing what was loaded at ${clockOf(this.loadedAt, now)}.`,
        }),
      board.notes.map((text) => h('p', { class: 'sc-note muted', text })),
      found.map((g) =>
        h(
          'section',
          { class: 'sc-group' },
          h('h2', { text: g.group }),
          h(
            'ul',
            { class: 'sc-list' },
            g.rows.map((row) => rowEl(this.ctx, row, this, now)),
          ),
        ),
      ),
      !found.length && quiet('No schedules.', 'sc-none'),
    );
    if (focused) this.rowNode(focused)?.focus({ preventScroll: true });
  }

  retry() {
    return button(h, 'Retry', () => this.load(true), { 'data-testid': 'sc-retry' });
  }

  rowNode(key) {
    return this.body.querySelector(`.sc-row[data-key="${CSS.escape(key)}"]`);
  }

  open(schedule) {
    runsSheet(this.ctx, schedule, this.zones);
  }

  async toggle(row, via = 'click') {
    const on = !row.on;
    if (row.readonly || this.locked || this.pending.has(row.name)) return;
    const typed = await confirmToggle(this.ctx, row, on);
    if (typed === null) return;
    this.pending.add(row.name);
    this.draw();
    const { ui } = this.ctx.sdk;
    try {
      const done = await this.ctx.set(row.name, toggleBody(on, typed, via));
      ui.toast(done.text);
    } catch (error) {
      ui.toast(`${row.name}: ${errText(error)}`, { tone: 'error' });
    }
    this.pending.delete(row.name);
    await this.load();
  }

  /** The keys of the page: j, k, Enter, Space, r. */
  run(key) {
    if (key === 'r') return this.load(true);
    const rows = this.rows || [];
    if (!rows.length) return undefined;
    let at = rows.findIndex((row) => row.key === this.selected);
    if (key === 'j' || key === 'k') {
      at = at < 0 ? 0 : Math.min(rows.length - 1, Math.max(0, at + (key === 'j' ? 1 : -1)));
      return this.select(rows[at].key);
    }
    const row = rows[at];
    if (!row) return undefined;
    if (key === 'Space') return this.toggle(row, 'key');
    return row.schedules.length ? this.open(row.schedules[0]) : undefined;
  }

  select(key) {
    this.selected = key;
    for (const node of this.body.querySelectorAll('.sc-row'))
      node.classList.toggle('sc-sel', node.dataset.key === key);
    const node = this.rowNode(key);
    node?.focus({ preventScroll: true });
    node?.scrollIntoView({ block: 'nearest' });
  }

  destroy() {
    clearInterval(this.timer);
    this.offs.forEach((off) => off());
    this.seq += 1;
    this.el.remove();
    if (this.ctx.page === this) this.ctx.page = null;
  }
}

export function createPage(ctx) {
  return (el) => {
    const page = new Page(ctx, el);
    ctx.page = page;
    page.load();
    return {
      update() {},
      focus: () => page.refresh.focus({ preventScroll: true }),
      destroy: () => page.destroy(),
    };
  };
}
