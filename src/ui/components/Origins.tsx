/** Where the questions of a subject came from, and whether those originals have changed since. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { hoardJson } from '@/data/hoardClient';
import { localIdsFor, serverIdFor } from '@/data/hoardSync';
import { familyLanguage } from './FamilyAddress';
import { useFamilyLinks } from './notebook/familyLinks';
import { Button } from './index';

export interface Origin { uri: string; title: string; app: string; how: 'table' | 'text'; questions: number; state: 'ok' | 'changed' | 'away' | 'gone'; proposal: string | null; checked: string; questionIds: string[] }

const COPY = {
  es: { ok: 'al día', changed: 'ha cambiado', away: 'su app no está abierta', gone: 'ya no existe', look: 'Mirar si ha cambiado', from: 'De dónde salen las preguntas', source: 'Sale de',
    one: 'pregunta', many: 'preguntas', same: 'Nada ha cambiado en los originales', changed_one: 'Un original ha cambiado: mira los cambios propuestos', changed_many: 'originales han cambiado: mira los cambios propuestos', failed: 'No se ha podido mirar.' },
  en: { ok: 'up to date', changed: 'has changed', away: 'its app is not open', gone: 'no longer exists', look: 'See if it has changed', from: 'Where the questions come from', source: 'From',
    one: 'question', many: 'questions', same: 'Nothing has changed in the originals', changed_one: 'One original has changed: see the proposed changes', changed_many: 'originals have changed: see the proposed changes', failed: 'Could not check.' },
};

export interface Origins { list: Origin[]; busy: boolean; message: string; look: () => Promise<void>; of: (questionId: string) => Origin | undefined }

/** Opening the subject lists its originals; `look` reads them again. */
export function useOrigins(subjectId: string | undefined, enabled: boolean): Origins {
  const [list, setList] = useState<Origin[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const ask = useCallback(async (look: boolean) => {
    if (!subjectId || !enabled) return [];
    const { origins } = await hoardJson<{ origins: Origin[] }>('/study/origins', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ subject: serverIdFor('subject', subjectId), look, ids: true }) });
    setList(origins);
    return origins;
  }, [subjectId, enabled]);
  useEffect(() => {
    setList([]); setMessage('');
    const read = () => { ask(false).catch(() => { /* the subject is not on the server yet */ }); };
    read();
    window.addEventListener('hypatia-synced', read);
    return () => window.removeEventListener('hypatia-synced', read);
  }, [ask]);
  return {
    list, busy, message,
    look: async () => {
      setBusy(true); setMessage('');
      const copy = COPY[familyLanguage()];
      try {
        const changed = (await ask(true)).filter((o) => o.state === 'changed').length;
        setMessage(changed === 0 ? copy.same : changed === 1 ? copy.changed_one : `${changed} ${copy.changed_many}`);
        if (changed) window.dispatchEvent(new CustomEvent('hypatia-proposals'));
      } catch { setMessage(copy.failed); } finally { setBusy(false); }
    },
    of: (id) => list.find((o) => o.questionIds.some((q) => localIdsFor('question', q).includes(id))),
  };
}

const APP = (id: string) => (id ? `${id[0].toUpperCase()}${id.slice(1)}` : '');

/** The name of an original; a family address opens the thing in the app that has it. */
export function OriginName({ origin }: { origin: Origin }) {
  const copy = COPY[familyLanguage()];
  const ref = useRef<HTMLSpanElement>(null);
  const family = origin.uri.startsWith('hoard://');
  useFamilyLinks(ref, family ? origin.uri : '');
  return (
    <span ref={ref} title={origin.uri}>
      {origin.title}
      {family && <> · <a href={origin.uri} data-hoard-uri={origin.uri} className="text-amber-500">{origin.uri}</a></>}
      <span className={origin.state === 'ok' ? 'text-ink-500' : 'text-amber-400'}>{origin.app ? `, ${APP(origin.app)}` : ''}, {copy[origin.state]}</span>
    </span>
  );
}

export function originSource() {
  return COPY[familyLanguage()].source;
}

export function OriginsList({ origins }: { origins: Origins }) {
  const copy = COPY[familyLanguage()];
  if (!origins.list.length) return null;
  return (
    <section className="flex flex-col gap-2" data-testid="origins">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-xs font-medium text-ink-500 uppercase tracking-widest">{copy.from}</h2>
        <Button size="sm" variant="ghost" loading={origins.busy} onClick={() => void origins.look()}>{copy.look}</Button>
      </div>
      {origins.list.map((o) => (
        <div key={o.uri + o.how} className="flex items-center gap-3 p-3 bg-ink-900 border border-ink-700 rounded-xl text-sm text-ink-200">
          <span className="flex-1 min-w-0 break-words"><OriginName origin={o} /></span>
          <span className="text-xs text-ink-500 flex-shrink-0">{o.questions} {o.questions === 1 ? copy.one : copy.many}</span>
        </div>
      ))}
      {origins.message && <p role="status" className="text-xs text-ink-400">{origins.message}</p>}
    </section>
  );
}
