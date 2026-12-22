import { hoardJson } from './hoardClient';

type Opened = { ok: boolean; opened?: boolean; url?: string };
type Gestures = { openMode?: () => string; arrive?: (answer: Opened) => unknown };

export async function openFamilyAddress(uri: string, locator?: string | null): Promise<void> {
  const gestures = (window as Window & { hoardGestures?: Gestures }).hoardGestures;
  const result = await hoardJson<Opened>('/family/open', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ uri, locator, start: true, mode: gestures?.openMode?.() }),
  });
  if (!result.ok) throw new Error('The family address could not be opened.');
  // A phone, or a computer that is not the Hub's, has no window to bring: the page goes there itself (hoardGestures.arrive).
  if (result.url && !result.opened) gestures?.arrive?.(result);
}
