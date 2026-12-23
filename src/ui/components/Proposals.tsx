/** The changes an agent (or a changed original) proposes for a subject, each kept or discarded by the person. */
import { useEffect, useState } from 'react';
import { serverIdFor, syncNow } from '@/data/hoardSync';
import { familyAddress, familyLanguage } from './FamilyAddress';
import { Button, Card } from './index';

interface Change { id: string; op: 'set' | 'insert' | 'delete' | 'call'; path: string; label: string; reason: string; status: 'pending' | 'kept' | 'discarded' | 'stale'; before: unknown; after: unknown }
interface Store {
  changes: Change[]; busy: boolean; error: string;
  subscribe: (fn: () => void) => () => void; refresh?: () => Promise<unknown>;
  decide: (body: { keep?: string[]; discard?: string[] }) => Promise<unknown>;
  undo: (id?: string) => Promise<unknown>;
}
interface Api { store: (uri: string) => Store }

const SCRIPT = '/api/family/proposals.js';

const COPY = {
  es: { title: 'Cambios propuestos', keep: 'Conservar', discard: 'Descartar', keepAll: 'Conservar todo', discardAll: 'Descartar todo', undo: 'Deshacer',
    kept: 'Conservado', discarded: 'Descartado', stale: 'Ya no encaja', yes: 'sí', no: 'no' },
  en: { title: 'Proposed changes', keep: 'Keep', discard: 'Discard', keepAll: 'Keep all', discardAll: 'Discard all', undo: 'Undo',
    kept: 'Kept', discarded: 'Discarded', stale: 'No longer applies', yes: 'yes', no: 'no' },
};

/** A value of a change as plain text: a question, an option, a list or a single value. */
function plain(value: unknown, copy: (typeof COPY)['es']): string {
  if (value === null || value === undefined) return '';
  if (typeof value === 'boolean') return value ? copy.yes : copy.no;
  if (Array.isArray(value)) return value.map((v) => plain(v, copy)).filter(Boolean).join(', ');
  if (typeof value === 'object') {
    const o = value as Record<string, unknown>;
    const main = o.prompt ?? o.title ?? o.name ?? o.text ?? o.accepted;
    const answer = o.modelAnswer ?? o.content;
    return [plain(main, copy), plain(answer, copy)].filter(Boolean).join(' — ');
  }
  return String(value);
}

export function ProposalsPanel({ subjectId, enabled }: { subjectId: string | undefined; enabled: boolean }) {
  const [store, setStore] = useState<Store | null>(null);
  const [, setTurn] = useState(0);
  useEffect(() => {
    setStore(null);
    if (!enabled || !subjectId) return;
    const uri = familyAddress('subject', serverIdFor('subject', subjectId));
    let off = () => {};
    let gone = false;
    let made: Store | null = null;
    import(/* @vite-ignore */ SCRIPT).then((loaded: { default?: Api } & Api) => {
      if (gone) return;
      made = (loaded.default ?? loaded).store(uri);
      setStore(made);
      off = made.subscribe(() => setTurn((n) => n + 1));
    }).catch(() => { /* an older server: the subject works as always */ });
    // What is kept arrives through the ordinary sync; the page then reads it again.
    const applied = () => { void syncNow(); };
    const look = () => { void made?.refresh?.(); };
    document.addEventListener('hoard-proposal-applied', applied);
    window.addEventListener('hypatia-proposals', look);
    return () => { gone = true; off(); document.removeEventListener('hoard-proposal-applied', applied); window.removeEventListener('hypatia-proposals', look); };
  }, [subjectId, enabled]);

  const copy = COPY[familyLanguage()];
  const changes = (store?.changes ?? []).filter((c) => ['pending', 'stale', 'kept', 'discarded'].includes(c.status));
  if (!store || !changes.length) return null;
  const waiting = changes.filter((c) => c.status === 'pending').map((c) => c.id);
  return (
    <Card>
      <div data-testid="proposals" className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-lg text-ink-100">{copy.title}</h2>
          {waiting.length > 0 && (
            <div className="flex gap-2">
              <Button size="sm" variant="ghost" disabled={store.busy} onClick={() => void store.decide({ discard: waiting })}>{copy.discardAll}</Button>
              <Button size="sm" disabled={store.busy} onClick={() => void store.decide({ keep: waiting })}>{copy.keepAll}</Button>
            </div>
          )}
        </div>
        {store.error && <p role="alert" className="text-sm text-rose-400">{store.error}</p>}
        {changes.map((c) => {
          const before = plain(c.before, copy);
          const after = plain(c.after, copy);
          return (
            <div key={c.id} className="p-3 bg-ink-900 border border-ink-700 rounded-xl flex flex-col gap-1.5">
              <p className="text-sm text-ink-200 break-words">{c.label || c.path}</p>
              {before && <p className="text-sm text-ink-500 line-through break-words whitespace-pre-wrap">{before}</p>}
              {after && c.op !== 'delete' && <p className="text-sm text-ink-100 break-words whitespace-pre-wrap">{after}</p>}
              {c.reason && <p className="text-xs text-ink-500 break-words">{c.reason}</p>}
              <div className="flex flex-wrap items-center gap-2">
                {c.status === 'pending' && <Button size="sm" variant="secondary" disabled={store.busy} onClick={() => void store.decide({ keep: [c.id] })}>{copy.keep}</Button>}
                {(c.status === 'pending' || c.status === 'stale') && <Button size="sm" variant="ghost" disabled={store.busy} onClick={() => void store.decide({ discard: [c.id] })}>{copy.discard}</Button>}
                {c.status !== 'pending' && <span className="text-xs text-ink-500">{copy[c.status]}</span>}
                {(c.status === 'kept' || c.status === 'discarded') && <Button size="sm" variant="ghost" disabled={store.busy} onClick={() => void store.undo(c.id)}>{copy.undo}</Button>}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
