// The Schedules page rules: grouping, the toggle guards, the texts.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as L from '../../src/orberad_schedules/static/logic.js';

process.env.TZ = 'UTC';
const NOW = Date.parse('2030-06-01T14:02:00Z') / 1000;
const board = {
  as_of: '2030-06-01T14:01:00Z',
  switches: [
    { id: 'odd', group: 'Misc', summary: '', on: true, guarded: false },
    { id: 'review', group: 'Code', summary: 'Review', on: true, guarded: false },
    { id: 'deploy', group: 'Site', summary: 'Deploy', on: false, guarded: true },
  ],
  schedules: [
    {
      id: 'cleanup',
      name: 'Cleanup',
      switch: null,
      kind: 'timer',
      human: 'hourly',
      next: '2030-06-02T08:00:00Z',
      active: true,
      last: { start: '2030-06-01T08:00:00Z', status: 'error' },
    },
    {
      id: 'review-am',
      name: 'Morning review',
      switch: 'review',
      human: 'every 3 h',
      next: '2030-06-01T17:00:00Z',
      active: true,
      last: { start: '2030-06-01T14:00:00Z', status: 'ok' },
    },
  ],
  agents: { 'review-am': ['box1/claude-1'] },
};

test('rel: past and future, units', () => {
  assert.equal(L.rel('2030-06-01T14:00:00Z', NOW), '2 min ago');
  assert.equal(L.rel('2030-06-01T16:00:00Z', NOW), 'in 2 h');
  assert.equal(L.rel('2030-05-30T14:02:00Z', NOW), '2 d ago');
  assert.equal(L.rel('2030-06-01T14:01:50Z', NOW), '10 s ago');
  assert.equal(L.rel('garbage', NOW), '');
  assert.equal(L.rel(null, NOW), '');
});

test("groups: the assistant's order, schedules joined by switch, free ones under Other", () => {
  const found = L.groups(board);
  assert.deepEqual(
    found.map((g) => g.group),
    ['Misc', 'Code', 'Site', 'Other'],
  );
  const review = found[1].rows[0];
  assert.equal(review.schedules[0].human, 'every 3 h');
  assert.deepEqual(review.agents, ['box1/claude-1']);
  const other = found[3].rows[0];
  assert.equal(other.name, 'Cleanup');
  assert.equal(other.readonly, true);
  assert.deepEqual(found[2].rows[0].schedules, []);
});

test('a switch group called Other stays last and takes the free schedules', () => {
  const found = L.groups({
    switches: [
      { id: 'a', group: 'Other' },
      { id: 'b', group: 'Code' },
    ],
    schedules: [{ id: 't', name: 't', switch: 'gone' }],
  });
  assert.deepEqual(
    found.map((g) => [g.group, g.rows.map((r) => r.name)]),
    [
      ['Code', ['b']],
      ['Other', ['a', 't']],
    ],
  );
});

test('toggle rules: only a guarded switch turned on needs the typed name', () => {
  const guarded = { name: 'deploy', guarded: true };
  const free = { name: 'review', guarded: false };
  assert.deepEqual(L.toggleNeeds(guarded, true), {
    typed: true,
    word: 'Type deploy to turn it on.',
  });
  assert.equal(L.toggleNeeds(guarded, false).typed, false);
  assert.equal(L.toggleNeeds(free, true).typed, false);
  assert.equal(L.toggleNeeds({ name: 'n', readonly: true }, true), null);
  assert.equal(L.typedOk(guarded, true, 'nope'), false);
  assert.equal(L.typedOk(guarded, true, ' deploy '), true);
  assert.equal(L.typedOk(guarded, false, ''), true);
  assert.equal(L.typedOk(free, true, ''), true);
  assert.deepEqual(L.toggleBody(true, ' deploy ', 'key'), {
    on: true,
    confirm: true,
    via: 'key',
    typed: 'deploy',
  });
  assert.deepEqual(L.toggleBody(false), { on: false, confirm: true, via: 'click' });
});

test('lineOf, lastOf and headNote', () => {
  const [review] = L.groups(board)[1].rows;
  assert.equal(L.lineOf(review.schedules[0], NOW), 'every 3 h · next in 3 h · last ok 2 min ago');
  assert.equal(L.lineOf(null, NOW), '');
  assert.equal(L.lineOf({ human: 'x', next: '2030-06-01T16:00:00Z', active: false }, NOW), 'x');
  const running = { last: { start: '2030-06-01T14:00:00Z', status: 'running' } };
  assert.equal(L.lineOf(running, NOW), 'running, started 2 min ago');
  const row = { schedules: [{ last: null }, ...board.schedules] };
  assert.equal(L.lastOf(row).status, 'ok');
  assert.equal(L.headNote(board, NOW), 'as of 14:01');
  const stale = { ...board, stale: { since: '2030-05-31T13:40:00Z' } };
  assert.equal(L.headNote(stale, NOW), 'as of 14:01 · out of date since 31 May 13:40');
});

test('duration, dots and chips', () => {
  assert.equal(L.duration('2030-06-01T01:00:00Z', '2030-06-01T01:12:00Z'), '12 min');
  assert.equal(L.duration('2030-06-01T01:00:00Z', '2030-06-01T01:00:20Z'), '20 s');
  assert.equal(L.duration('2030-06-01T01:00:00Z', null), '');
  assert.equal(L.dotOf('off'), 'skipped');
  assert.equal(L.dotOf(undefined), 'none');
  assert.deepEqual(L.chips(Array.from({ length: 9 }, (_, i) => i)), {
    shown: [0, 1, 2, 3, 4, 5],
    more: 3,
  });
  assert.deepEqual(L.chips(null), { shown: [], more: 0 });
});

test("zoneNote: a clock schedule's own zone, named only when it is not the browser's", () => {
  const paris = { expr: '15 4 * * *', tz: 'Europe/Paris' };
  assert.equal(L.zoneNote(paris, 'UTC'), 'Europe/Paris');
  assert.equal(L.zoneNote(paris, 'Europe/Paris'), '');
  // no zone of its own: the setting's
  assert.equal(L.zoneNote({ expr: '0 */3 * * *', tz: '' }, 'UTC', 'Europe/Paris'), 'Europe/Paris');
  assert.equal(L.zoneNote({ expr: '0 */3 * * *', tz: '' }, 'UTC', 'UTC'), '');
  assert.equal(L.zoneNote({ expr: '0 */3 * * *' }, 'Asia/Tokyo'), 'UTC');
  // not by the clock: no zone
  assert.equal(L.zoneNote({ expr: 'every 15 min', tz: 'Europe/Paris' }, 'UTC'), '');
  assert.equal(L.zoneNote({ expr: '', tz: 'Europe/Paris' }, 'UTC'), '');
  assert.equal(L.zoneNote(null, 'UTC'), '');
  const line = { ...paris, human: '04:15 daily', active: true, next: '2030-06-02T02:15:00Z' };
  const here = { here: 'UTC', fallback: 'UTC' };
  assert.equal(L.lineOf(line, NOW, here), '04:15 daily (Europe/Paris) · next in 12 h');
  assert.equal(L.lineOf(line, NOW, { here: 'Europe/Paris' }), '04:15 daily · next in 12 h');
  assert.equal(L.lineOf(line, NOW), '04:15 daily · next in 12 h');
});
