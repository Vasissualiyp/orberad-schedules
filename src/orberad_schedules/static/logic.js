// The Schedules page, the pure part: grouping, the toggle rules, the one-line texts. No DOM.
const epoch = (v) => (typeof v === 'number' ? v : v ? Date.parse(v) / 1000 : NaN);
const DOTS = { ok: 'ok', error: 'error', running: 'running', skipped: 'skipped', off: 'skipped' };
export const STATUS_WORDS = {
  ok: 'ok',
  error: 'failed',
  running: 'running',
  skipped: 'skipped',
  off: 'off',
};
export const OTHER = 'Other';
export const dotOf = (status) => DOTS[status] || 'none';

/** "5 min ago", "3 h ago", "2 d ago", "in 40 min" for an ISO time; '' when unreadable. */
export function rel(iso, now) {
  const t = epoch(iso);
  if (!Number.isFinite(t)) return '';
  const d = t - now;
  const a = Math.abs(d);
  const n =
    a < 60
      ? Math.max(1, Math.round(a)) + ' s'
      : a < 5400
        ? Math.round(a / 60) + ' min'
        : a < 172800
          ? Math.round(a / 3600) + ' h'
          : Math.round(a / 86400) + ' d';
  return d >= 0 ? 'in ' + n : n + ' ago';
}

/** Rows per switch group, in the order the assistant sent the groups; then the schedules that no
 *  switch gates, read only, under "Other". */
export function groups(board) {
  const agents = board.agents || {};
  const gated = new Map((board.switches || []).map((s) => [s.id, []]));
  const free = [];
  for (const s of board.schedules || []) (gated.get(s.switch) || free).push(s);
  const chipsOf = (list) => list.flatMap((s) => agents[s.id] || []);
  const out = new Map();
  const add = (group, row) => (out.get(group) || out.set(group, []).get(group)).push(row);
  for (const sw of board.switches || []) {
    const schedules = gated.get(sw.id);
    add(sw.group || OTHER, {
      key: `switch:${sw.id}`,
      name: sw.id,
      summary: sw.summary,
      on: !!sw.on,
      guarded: !!sw.guarded,
      readonly: false,
      schedules,
      agents: chipsOf(schedules),
    });
  }
  for (const s of free)
    add(OTHER, {
      key: `schedule:${s.id}`,
      name: s.name,
      summary: s.kind,
      on: !!s.active,
      guarded: false,
      readonly: true,
      schedules: [s],
      agents: chipsOf([s]),
    });
  return [...out.entries()]
    .sort((a, b) => (a[0] === OTHER) - (b[0] === OTHER))
    .map(([group, rows]) => ({ group, rows }));
}

/** What a press on the toggle of `row` needs before it is sent: a confirm sheet always, the typed
 *  name only when turning a guarded switch on. null: not toggleable. */
export function toggleNeeds(row, on) {
  if (row.readonly) return null;
  const typed = !!(on && row.guarded);
  return { typed, word: typed ? `Type ${row.name} to turn it on.` : '' };
}
export const typedOk = (row, on, typed) =>
  !(on && row.guarded) || String(typed || '').trim() === row.name;
export const toggleBody = (on, typed, via = 'click') => ({
  on,
  confirm: true,
  via,
  ...(typed ? { typed: String(typed).trim() } : {}),
});

function lastPart(last, now) {
  if (!last?.status) return '';
  if (last.status === 'running') return `running, started ${rel(last.start, now)}`;
  return `last ${STATUS_WORDS[last.status] || last.status} ${rel(last.start, now)}`;
}

/** The browser's time zone. */
export const hereZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

const CRON = /^\s*\S+(\s+\S+){4}\s*$/;

/** The zone a schedule's wall-clock times are in, when it is not the browser's: '' otherwise, and
 *  for schedules that do not run by the clock ("every 15 min"). `fallback` is the setting
 *  `timezone`, used by schedules that name no zone. */
export function zoneNote(schedule, here, fallback = 'UTC') {
  if (!schedule || !CRON.test(schedule.expr || '')) return '';
  const zone = schedule.tz || fallback || 'UTC';
  return zone === here ? '' : zone;
}

/** The line of a schedule: how often (and in which zone, when not the browser's), next run, last
 *  run. `zones` = {here, fallback}; without it no zone is named. */
export function lineOf(schedule, now, zones) {
  if (!schedule) return '';
  const zone = zones ? zoneNote(schedule, zones.here, zones.fallback) : '';
  return [
    [schedule.human, zone && `(${zone})`].filter(Boolean).join(' '),
    schedule.next && schedule.active !== false ? 'next ' + rel(schedule.next, now) : '',
    lastPart(schedule.last, now),
  ]
    .filter(Boolean)
    .join(' · ');
}

/** The newest last run among the schedules of a row. */
export function lastOf(row) {
  return row.schedules
    .map((s) => s.last)
    .filter(Boolean)
    .sort((a, b) => epoch(b.start) - epoch(a.start))[0];
}

/** "14:02" today, "1 Jun 14:02" on another day; '' when unreadable. */
export function clockOf(iso, now) {
  const t = epoch(iso);
  if (!Number.isFinite(t)) return '';
  const at = new Date(t * 1000);
  const time = at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  if (at.toDateString() === new Date(now * 1000).toDateString()) return time;
  return `${at.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })} ${time}`;
}

/** The header line: when the data was true, and since when it is out of date. */
export function headNote(board, now) {
  const parts = [];
  if (board.as_of) parts.push(`as of ${clockOf(board.as_of, now)}`);
  if (board.stale) {
    const since = clockOf(board.stale.since, now);
    parts.push(since ? `out of date since ${since}` : 'out of date');
  }
  return parts.join(' · ');
}

/** "40 s", "12 min", "2 h"; '' while it runs or when unreadable. */
export function duration(start, end) {
  const s = epoch(end) - epoch(start);
  if (!Number.isFinite(s) || s < 0) return '';
  if (s < 90) return `${Math.round(s)} s`;
  return s < 5400 ? `${Math.round(s / 60)} min` : `${Math.round(s / 3600)} h`;
}

/** Agents a schedule started: the first `max` and the count of the rest. */
export function chips(agents, max = 6) {
  const a = agents || [];
  return { shown: a.slice(0, max), more: Math.max(0, a.length - max) };
}
