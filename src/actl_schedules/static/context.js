// What the parts of the page share: the routes, their error sentences and the names of agents.
const BASE = '/api/x/schedules/';

export function makeCtx(sdk) {
  return {
    sdk,
    page: null, // the page that is shown, for the keys and the live updates
    board: (fresh) => sdk.api.get(BASE + 'board', fresh ? { fresh: 1 } : undefined),
    runs: (query) => sdk.api.get(BASE + 'runs', query),
    set: (name, body) =>
      sdk.api.post(BASE + 'switches/' + encodeURIComponent(name), body, { via: body.via }),
    card: (ref) => sdk.state.get().fleet?.cards?.[ref] || null,
    /** The name of an agent, never its ref. */
    agentName(ref) {
      const card = this.card(ref);
      return card?.name || card?.title || card?.sid || 'an ended agent';
    },
    openAgent: (ref) => sdk.nav.go(sdk.nav.agent(ref)),
  };
}

export function errText(error) {
  if (error?.code === 'viewer') return 'Not available on this device.';
  if (error?.code === 'unavailable') return 'Your assistant cannot be reached right now.';
  const text = error?.message || 'Something went wrong';
  return text.charAt(0).toUpperCase() + text.slice(1) + (text.endsWith('.') ? '' : '.');
}

export const button = (h, text, onclick, extra = {}) =>
  h('button', { type: 'button', ...extra, class: ['btn', extra.class].join(' '), onclick, text });
