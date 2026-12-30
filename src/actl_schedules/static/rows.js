// One row of the board: the toggle, the name and its schedules, the last run's dot, the agents.
import { h } from './dom.js';
import { STATUS_WORDS, chips, dotOf, lastOf, lineOf } from './logic.js';

/** The agents a schedule started; a press opens one. `before` runs first (to close a sheet). */
export function chipRow(ctx, agents, before) {
  const { shown, more } = chips(agents);
  if (!shown.length) return null;
  return h(
    'span',
    { class: 'sc-chips' },
    shown.map((ref) =>
      h('button', {
        type: 'button',
        class: 'btn sc-chip',
        dataset: { testid: 'sc-agent', agent: ref },
        text: ctx.agentName(ref),
        onclick: () => {
          before?.();
          ctx.openAgent(ref);
        },
      }),
    ),
    more > 0 && h('span', { class: 'muted', text: `+${more}` }),
  );
}

function toggle(row, view) {
  if (row.readonly) return h('span', { class: 'sc-tg' });
  const input = h('input', {
    type: 'checkbox',
    role: 'switch',
    class: 'sc-sw',
    checked: row.on,
    disabled: !!view.locked || view.pending.has(row.name),
    'aria-label': row.name,
    title: view.locked || null,
    dataset: { testid: `sc-toggle-${row.name}` },
  });
  input.addEventListener('change', () => {
    input.checked = row.on; // it moves only when the assistant says so
    view.toggle(row);
  });
  return h('label', { class: 'sc-tg' }, input);
}

function openers(row, view, now) {
  const [first, ...rest] = row.schedules;
  const many = row.schedules.length > 1;
  const line = (s) => [many ? s.name : '', lineOf(s, now, view.zones)].filter(Boolean).join(': ');
  const head = [
    h(
      'span',
      { class: 'sc-name' },
      h('b', { text: row.name }),
      row.guarded && h('span', { class: 'sc-mark', text: 'needs confirmation' }),
    ),
    h('span', { class: 'sc-summary muted', text: row.summary }),
    first && h('span', { class: 'sc-line', text: line(first) }),
  ];
  return [
    first
      ? h('button', { type: 'button', class: 'sc-open', onclick: () => view.open(first) }, head)
      : h('div', { class: 'sc-open' }, head),
    rest.map((s) =>
      h('button', {
        type: 'button',
        class: 'sc-open sc-line',
        text: line(s),
        onclick: () => view.open(s),
      }),
    ),
  ];
}

export function rowEl(ctx, row, view, now) {
  const last = lastOf(row);
  const word = last ? `last run ${STATUS_WORDS[last.status] || last.status}` : 'no run yet';
  return h(
    'li',
    {
      class: ['sc-row', !row.on && 'off', view.selected === row.key && 'sc-sel']
        .filter(Boolean)
        .join(' '),
      tabindex: '-1',
      dataset: { testid: `sc-row-${row.name}`, key: row.key, on: String(row.on) },
    },
    toggle(row, view),
    h('div', { class: 'sc-main' }, openers(row, view, now)),
    h('span', {
      class: 'sc-dot',
      dataset: { s: dotOf(last?.status) },
      title: word,
      role: 'img',
      'aria-label': word,
    }),
    chipRow(ctx, row.agents),
  );
}
