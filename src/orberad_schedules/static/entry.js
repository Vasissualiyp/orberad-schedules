// Schedules in the browser: the page, its keys and the live updates.
import { makeCtx } from './context.js';

// What the keys do on the page: id, key, label.
export const COMMANDS = [
  ['down', 'j', 'Next schedule'],
  ['up', 'k', 'Previous schedule'],
  ['open', 'Enter', 'Show the runs'],
  ['toggle', 'Space', 'Turn the switch on or off'],
  ['refresh', 'r', 'Load again'],
];

export function register(sdk) {
  const ctx = makeCtx(sdk);
  sdk.points.contribute('core.pages', {
    id: 'schedules',
    title: 'Schedules',
    icon: 'clock',
    key: 'g S',
    route: '/app/x/schedules',
    section: 'plugins',
    gate: (session) => session.role === 'owner',
    load: () => import('./page.js').then((m) => m.createPage(ctx)),
  });
  for (const [id, key, label] of COMMANDS)
    sdk.points.contribute('core.commands', {
      id: `schedules.${id}`,
      label,
      keys: [key],
      scope: 'page:schedules',
      group: 'Schedules',
      when: () => !!ctx.page?.el.isConnected,
      run: () => ctx.page?.run(key),
    });
  sdk.events.on('x.schedules.changed', () => ctx.page?.load());
}
