// The screens are written in Spanish. When the browser is in English (the test the rest of the app uses), each
// sentence is looked up in lang-en.ts on its way to the page: the JSX of the app is made through this folder
// (see `jsxImportSource` in vite.config.ts). Text the person wrote only changes if it is exactly one of those sentences.
import { EN, PATTERNS } from '../lang-en';

export const ENGLISH = typeof navigator !== 'undefined' && navigator.language.toLowerCase().startsWith('en');

const filled = ENGLISH
  ? PATTERNS.map(([es, en]) => ({ es: new RegExp(`^${es.split('{}').map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('([\\s\\S]*?)')}$`), en }))
  : [];

export function say(text: string): string {
  if (!ENGLISH) return text;
  const bare = text.trim();
  if (!bare) return text;
  if (Object.prototype.hasOwnProperty.call(EN, bare)) return text.replace(bare, () => EN[bare]);
  for (const { es, en } of filled) {
    const found = es.exec(bare);
    if (!found) continue;
    let next = 1;
    return text.replace(bare, () => en.replace(/\{\}/g, () => found[next++] ?? ''));
  }
  return text;
}

const SPOKEN = ['placeholder', 'title', 'aria-label', 'alt', 'label'];
const child = (value: unknown): unknown => (typeof value === 'string' ? say(value) : Array.isArray(value) ? value.map(child) : value);

export function spoken(type: unknown, props: Record<string, unknown> | null): Record<string, unknown> | null {
  if (!ENGLISH || !props || typeof type !== 'string') return props;
  const shown: Record<string, unknown> = { ...props };
  for (const name of SPOKEN) if (typeof shown[name] === 'string') shown[name] = say(shown[name] as string);
  // An option without a value sends its text: the value stays as written when the text is translated.
  const children = ([] as unknown[]).concat(shown.children ?? []);
  if (type === 'option' && shown.value === undefined && children.every((c) => typeof c === 'string' || typeof c === 'number')) shown.value = children.join('');
  if ('children' in shown) shown.children = child(shown.children);
  return shown;
}

if (ENGLISH && typeof window !== 'undefined') {
  const confirmAsked = window.confirm.bind(window);
  const alertAsked = window.alert.bind(window);
  const promptAsked = window.prompt.bind(window);
  window.confirm = (message) => confirmAsked(say(String(message ?? '')));
  window.alert = (message) => alertAsked(say(String(message ?? '')));
  window.prompt = (message, value) => promptAsked(say(String(message ?? '')), value);
}

/** The locale dates and numbers are written in, to go with the language of the screens. */
export const DATES = ENGLISH ? 'en-GB' : 'es-ES';
