import { useEffect, useState } from 'react';
import { familyCopy } from '@/ui/components/FamilyAddress';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { EmptyState, Button } from '@/ui/components';
import { useHoardDetection, isHoardMode } from '@/data/hoardMode';
import { LOCATE_KINDS, locateItem, type Located, type LocateKind } from '@/data/hoardClient';
import { localIdsFor } from '@/data/hoardSync';
import { KIND_TABLE, type RecordKind } from '@/data/hoardSyncCore';
import { db } from '@/data/db';

const SUBJECT_TABS = {
  topic: { tab: 'topics', record: 'topic' },
  concept: { tab: 'concepts', record: 'keyConcept' },
  exam: { tab: 'exams', record: 'exam' },
} as const;

/** The local (IndexedDB) id of a server record: the one of its aliases this browser has. */
async function localId(kind: RecordKind, serverId: string): Promise<string> {
  const ids = localIdsFor(kind, serverId);
  const table = db.table(KIND_TABLE[kind]);
  for (const id of ids) if (await table.get(id)) return id;
  return serverId;
}

/** The address inside the app of a located item. */
export async function addressOf(found: Located, chunk?: string | null): Promise<string> {
  const subjectId = found.subjectId ? await localId('subject', found.subjectId) : '';
  const subject = encodeURIComponent(subjectId);
  const params = new URLSearchParams();
  if (found.kind === 'subject') return `/subject/${subject}?arrived=1`;
  if (found.kind === 'session' && found.itemId) {
    const sessionId = encodeURIComponent(await localId('session', found.itemId));
    return `/${found.completed ? 'results' : 'practice'}/${sessionId}?arrived=1`;
  }
  if (found.kind === 'deliverable' && found.itemId) {
    params.set('subject', subjectId);
    params.set('item', await localId('deliverable', found.itemId));
    return `/deliverables?${params}`;
  }
  if (found.itemId && (found.kind === 'topic' || found.kind === 'concept' || found.kind === 'exam')) {
    const { tab, record } = SUBJECT_TABS[found.kind];
    params.set('tab', tab);
    params.set('arrivedItem', await localId(record, found.itemId));
    return `/subject/${subject}?${params}`;
  }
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
  const [error, setError] = useState<{ address: string; type: 'missing' | 'missingPassage' | 'failed' }>();
  const [attempt, setAttempt] = useState(0);
  const chunk = searchParams.get('chunk');
  const copy = familyCopy();
  const address = JSON.stringify([kind, id, chunk, attempt]);
  const supported = LOCATE_KINDS.includes(kind as LocateKind) && !!id;
  const currentError = error?.address === address ? error.type : null;

  useEffect(() => {
    if (detection !== 'on' || !isHoardMode() || !supported) return;
    let cancelled = false;
    const controller = new AbortController();
    const chunkId = chunk && /^\d+$/.test(chunk) ? Number(chunk) : undefined;
    if (chunk !== null && (!Number.isSafeInteger(chunkId) || !chunkId || chunkId < 1)) {
      setError({ address, type: 'missingPassage' });
      return;
    }
    locateItem(kind as LocateKind, id, chunkId, controller.signal)
      .then(async (found) => {
        if (cancelled) return;
        if (chunkId !== undefined && !found.passage) {
          setError({ address, type: 'missingPassage' });
          return;
        }
        const to = await addressOf(found, chunk);
        if (!cancelled) navigate(to, { replace: true, state: { passage: found.passage } });
      })
      .catch((e) => {
        if (cancelled) return;
        const status = (e as { status?: number })?.status;
        setError({ address, type: status === 404 ? 'missing' : 'failed' });
      });
    return () => { cancelled = true; controller.abort(); };
  }, [detection, supported, kind, id, chunk, navigate, address]);

  if (detection !== 'off' && supported && !currentError) {
    return (
      <div className="min-h-screen bg-ink-950 flex items-center justify-center" role="status" aria-live="polite">
        <p className="text-sm text-ink-500">{copy.opening}</p>
      </div>
    );
  }
  return (
    <div className="min-h-screen bg-ink-950 text-ink-100 flex items-center justify-center px-4">
      <EmptyState
        title={!supported ? copy.unsupported : currentError ? copy[currentError] : copy.failed}
        action={(
          <div className="flex flex-wrap justify-center gap-2">
            {currentError === 'failed' && <Button onClick={() => setAttempt((n) => n + 1)}>{copy.retry}</Button>}
            <Button variant="secondary" onClick={() => navigate('/', { replace: true })}>{copy.home}</Button>
          </div>
        )}
      />
    </div>
  );
}
