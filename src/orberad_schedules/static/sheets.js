// The two sheets: the confirmation of a switch and the runs of a schedule.
import { clear, h } from './dom.js';
import { button, errText } from './context.js';
import {
  STATUS_WORDS,
  clockOf,
  dotOf,
  duration,
  rel,
  toggleNeeds,
  typedOk,
  zoneNote,
} from './logic.js';
import { chipRow } from './rows.js';

const DAY = 86400;
const NEXT_SHOWN = 10;
const AHEAD_DAYS = 31;

/** -> the typed name ('' when none is needed), or null when the person backed out. */
export function confirmToggle(ctx, row, on) {
  const need = toggleNeeds(row, on);
  const word = on ? 'Turn on' : 'Turn off';
  return new Promise((resolve) => {
    let done = false;
    let sheet = null;
    const fin = (value) => {
      if (done) return;
      done = true;
      resolve(value);
      sheet?.close();
    };
    const input = need.typed
      ? h('input', {
          type: 'text',
          autocomplete: 'off',
          autocapitalize: 'none',
          spellcheck: 'false',
          'aria-label': 'Switch name',
          'data-autofocus': '',
          'data-testid': 'sc-typed',
        })
      : null;
    const ok = button(h, word, () => fin(input ? input.value : ''), {
      class: 'primary',
      'data-testid': 'sc-confirm-ok',
      disabled: !!input,
    });
    input?.addEventListener('input', () => (ok.disabled = !typedOk(row, on, input.value)));
    input?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !ok.disabled) ok.click();
    });
    const body = h(
      'div',
      { class: 'sc-confirm', 'data-testid': 'sc-confirm' },
      h('p', { text: row.summary || row.name }),
      need.typed &&
        h('p', {
          class: 'sc-warn',
          text: 'This runs unattended and spends shared resources. ' + need.word,
        }),
      input,
      h(
        'div',
        { class: 'sc-actions' },
        button(h, 'Cancel', () => fin(null), { 'data-testid': 'sc-confirm-cancel' }),
        ok,
      ),
    );
    sheet = ctx.sdk.ui.sheet(`${word} ${row.name}?`, body, { onClose: () => fin(null) });
  });
}

function runRow(ctx, run, now, close) {
  const word = STATUS_WORDS[run.status] || run.status;
  return h(
    'li',
    { class: 'sc-run', dataset: { testid: 'sc-run', run: run.id } },
    h('span', { class: 'sc-dot', dataset: { s: dotOf(run.status) }, 'aria-hidden': 'true' }),
    h('span', { class: 'sc-run-when', text: clockOf(run.start, now) }),
    h('span', {
      class: 'sc-run-what',
      text: [word, duration(run.start, run.end)].filter(Boolean).join(' · '),
    }),
    run.detail && h('span', { class: 'sc-run-detail', text: run.detail }),
    chipRow(ctx, run.agents, close),
  );
}

function answerParts(ctx, answer, now, close, zone, here) {
  const next = (answer.next_runs || []).slice(0, NEXT_SHOWN);
  return [
    answer.stale &&
      h('p', {
        class: 'sc-warn',
        text: `Out of date since ${clockOf(answer.stale.since, now) || 'a while'}.`,
      }),
    h('h3', { text: 'Runs, last 7 days' }),
    answer.runs.length
      ? h(
          'ul',
          { class: 'sc-runs' },
          answer.runs.map((run) => runRow(ctx, run, now, close)),
        )
      : h('p', { class: 'muted', text: 'No runs in the last 7 days.' }),
    answer.truncated && h('p', { class: 'muted', text: 'Only the newest runs are shown.' }),
    h('h3', { text: 'Next runs' }),
    zone &&
      next.length > 0 &&
      h('p', {
        class: 'muted sc-zone',
        'data-testid': 'sc-zone',
        text: `In your time zone (${here}). The schedule follows ${zone} time.`,
      }),
    next.length
      ? h(
          'ol',
          { class: 'sc-next', 'data-testid': 'sc-next' },
          next.map((n) => h('li', { text: `${clockOf(n.at, now)} (${rel(n.at, now)})` })),
        )
      : h('p', { class: 'muted', text: 'No upcoming runs known.' }),
  ];
}

/** The runs sheet of one schedule. Its title is the schedule's name from the start; until the
 *  answer is there it says so, and a failed load says that, never "no runs". `zones` =
 *  {here, fallback}: the next runs are in the browser's zone, and the sheet says so when the
 *  schedule keeps another. */
export function runsSheet(ctx, schedule, zones = {}) {
  const body = h('div', { class: 'sc-runsheet', 'data-testid': 'sc-runsheet' });
  const sheet = ctx.sdk.ui.sheet(schedule.name, body);
  const load = async () => {
    clear(body, h('p', { class: 'muted', role: 'status', text: 'Loading…' }));
    const now = Date.now() / 1000;
    let answer;
    try {
      answer = await ctx.runs({
        schedule: schedule.id,
        since: '7d',
        // whole hours, so that the assistant is not asked anew on every opening
        until: new Date((Math.ceil(now / 3600) * 3600 + AHEAD_DAYS * DAY) * 1000).toISOString(),
      });
      if (answer.source === null) throw new Error(answer.why);
    } catch (error) {
      clear(
        body,
        h('p', { class: 'sc-warn', 'data-testid': 'sc-runs-error', text: errText(error) }),
        button(h, 'Retry', load),
      );
      return;
    }
    const zone = zoneNote(schedule, zones.here, zones.fallback);
    clear(body, answerParts(ctx, answer, Date.now() / 1000, sheet.close, zone, zones.here));
  };
  load();
  return sheet;
}
