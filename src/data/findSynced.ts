/** Reads a record of this device; when it is not here yet (a link opened on a new device) it waits for one sync and looks again. */
import { getHoardDetection } from './hoardMode';

export async function findSynced<T>(read: () => Promise<T | undefined>): Promise<T | undefined> {
  const found = await read();
  if (found) return found;
  for (let i = 0; i < 40 && getHoardDetection() === 'pending'; i += 1) await new Promise((done) => setTimeout(done, 100));
  if (getHoardDetection() !== 'on') return undefined;
  const { syncNow } = await import('./hoardSync');
  await syncNow();
  return read();
}
