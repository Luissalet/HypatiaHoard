/**
 * OpenItem.tsx — "Abrir por URI" (hoard mode only)
 *
 * The central memory names Hypatia's items without their subject (hoard://hypatia/document/<source>,
 * hoard://hypatia/citation/<message|studio>:<id>, hoard://hypatia/question/<id>). The manifest
 * (x-family.open) sends them here: /open/source/:id?chunk=&page=, /open/citation/:id, /open/question/:id.
 * The server says which subject and place each one has (GET /api/notebook/locate) and this page moves,
 * replacing itself in the history, to the subject's page with the item selected. Read only.
 */

import { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { EmptyState, Button } from '@/ui/components';
import { useHoardDetection, isHoardMode } from '@/data/hoardMode';
import { locateItem, type Located, type LocateKind } from '@/data/hoardClient';
import { localIdsFor } from '@/data/hoardSync';
import type { RecordKind } from '@/data/hoardSyncCore';
import { db } from '@/data/db';

const KINDS: LocateKind[] = ['source', 'citation', 'question'];

/** The local (IndexedDB) id of a server record: the one of its aliases this browser has. */
async function localId(kind: RecordKind, serverId: string): Promise<string> {
  const ids = localIdsFor(kind, serverId);
  const table = kind === 'question' ? db.questions : db.subjects;
  for (const id of ids) if (await table.get(id)) return id;
  return serverId;
}

/** The address inside the app of a located item. */
export async function addressOf(found: Located, chunk?: string | null): Promise<string> {
  const subject = encodeURIComponent(await localId('subject', found.subjectId));
  const params = new URLSearchParams();
  if (found.kind === 'question' && found.questionId) {
    params.set('tab', 'questions');
    params.set('question', await localId('question', found.questionId));
    return `/subject/${subject}?${params}`;
  }
  if (found.kind === 'source' && found.sourceId) {
    params.set('tab', 'sources');
    params.set('source', found.sourceId);
    if (chunk && found.passage) params.set('chunk', chunk);
  } else if (found.tab === 'studio' && found.itemId) {
    params.set('tab', 'studio');
    params.set('item', found.itemId);
  } else if (found.chatId) {
    if (found.tab === 'tutor') params.set('tab', 'tutor');
    params.set('chat', found.chatId);
    if (found.messageId !== undefined) params.set('message', String(found.messageId));
  }
  return `/subject/${subject}/notebook?${params}`;
}

export function OpenItemPage() {
  const { kind = '', id = '' } = useParams<{ kind: string; id: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const detection = useHoardDetection();
  const [error, setError] = useState<string | null>(null);
  const chunk = searchParams.get('chunk');

  useEffect(() => {
    if (detection !== 'on' || !isHoardMode()) return;
    if (!KINDS.includes(kind as LocateKind) || !id) {
      setError('Este enlace no corresponde a ningún elemento de Hypatia.');
      return;
    }
    let cancelled = false;
    const chunkId = chunk && /^\d+$/.test(chunk) ? Number(chunk) : undefined;
    locateItem(kind as LocateKind, id, chunkId)
      .then(async (found) => {
        const to = await addressOf(found, chunkId !== undefined ? String(chunkId) : null);
        if (!cancelled) navigate(to, { replace: true });
      })
      .catch((e) => {
        if (cancelled) return;
        const status = (e as { status?: number })?.status;
        setError(status === 404
          ? 'Ese elemento ya no está en Hypatia (se borró o todavía no se ha sincronizado).'
          : e instanceof Error ? e.message : String(e));
      });
    return () => { cancelled = true; };
  }, [detection, kind, id, chunk, navigate]);

  if (detection !== 'off' && !error) {
    return (
      <div className="min-h-screen bg-ink-950 flex items-center justify-center" role="status" aria-live="polite">
        <p className="text-sm text-ink-500">Abriendo el elemento…</p>
      </div>
    );
  }
  return (
    <div className="min-h-screen bg-ink-950 text-ink-100 flex items-center justify-center px-4">
      <EmptyState
        title="No se puede abrir el elemento"
        description={error ?? 'Abrir un elemento concreto necesita el servidor de Hypatia\'s Hoard en tu PC.'}
        action={<Button variant="secondary" onClick={() => navigate('/', { replace: true })}>Ir al inicio</Button>}
      />
    </div>
  );
}