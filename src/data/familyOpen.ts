import { hoardJson } from './hoardClient';

export async function openFamilyAddress(uri: string, locator?: string | null): Promise<void> {
  const result = await hoardJson<{ ok: boolean }>('/family/open', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ uri, locator, start: true }),
  });
  if (!result.ok) throw new Error('The family address could not be opened.');
}
