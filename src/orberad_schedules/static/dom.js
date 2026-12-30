// A small element builder. Text only ever becomes text nodes: names, summaries and details come
// from another program.
const usable = (kid) => kid !== null && kid !== undefined && kid !== false && kid !== '';

/** `h(tag, attrs, ...kids)`: class, text, dataset, on<event>, boolean properties (checked,
 *  disabled, hidden), value; anything else is an attribute. */
export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs || {})) setOne(el, name, value);
  el.append(...kids.flat(2).filter(usable));
  return el;
}

function setOne(el, name, value) {
  if (value === undefined || value === null) return;
  if (name === 'class') el.className = value;
  else if (name === 'text') el.textContent = String(value);
  else if (name === 'dataset') Object.assign(el.dataset, value);
  else if (typeof value === 'function') el.addEventListener(name.slice(2), value);
  else if (['checked', 'disabled', 'hidden'].includes(name)) el[name] = !!value;
  else if (name === 'value') el.value = value;
  else el.setAttribute(name, String(value));
}

export const clear = (el, ...kids) => el.replaceChildren(...kids.flat(2).filter(usable));
