/**
 * HoardChip.tsx
 *
 * Sync state in the status bar: "Hypatia · sincronizado hace X".
 * Click → sync now. Rendered only in hoard mode.
 */

import { useEffect, useState } from 'react';
import { useStore } from '@/ui/store';
import { timeAgoEs } from '@/data/hoardSyncCore';
import { syncNow } from '@/data/hoardSync';

export function SyncState() {
  const status = useStore((s) => s.hoardStatus);
  const [, tick] = useState(0);

  // Refresh the relative time every 30 s
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 30_000);
    return () => clearInterval(t);
  }, []);

  const syncing = !!status?.syncing;
  const error = status?.error ?? null;
  const offline = status ? !status.connected : false;

  let label: string;
  if (syncing) label = 'sincronizando…';
  else if (offline) label = 'sin conexión';
  else if (error) label = 'error al sincronizar';
  else if (status?.lastSyncAt) {
    const ago = timeAgoEs(status.lastSyncAt);
    label = ago === 'ahora' ? 'sincronizado ahora' : `sincronizado ${ago}`;
  } else label = 'conectando…';

  const bad = !syncing && (offline || !!error);
  const title = error
    ? `${error}\nPulsa para reintentar.`
    : `Sincronización con Hypatia's Hoard (servidor local).${status?.rev ? ` Revisión ${status.rev}.` : ''} Pulsa para sincronizar ahora.`;

  return (
    <button type="button" onClick={() => { void syncNow(); }} disabled={syncing} title={title} className={`estado-sync ${bad ? 'text-rose-400' : ''}`}>
      {label.charAt(0).toUpperCase() + label.slice(1)}
    </button>
  );
}
