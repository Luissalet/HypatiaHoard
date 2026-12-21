import { useCallback, useEffect, useState } from 'react';
import { hoardJson } from '@/data/hoardClient';
import { localIdsFor, serverIdFor } from '@/data/hoardSync';
import { familyLanguage } from './FamilyAddress';
import { Icon } from './Icon';

export interface Origin { uri: string; title: string; app: string; how: 'table' | 'text'; questions: number; state: 'ok' | 'changed' | 'away' | 'gone'; proposal: string | null; checked: string; questionIds: string[] }

const COPY = {
  es: { ok: 'al día', changed: 'ha cambiado', away: 'su app no está abierta', gone: 'ya no existe', look: 'Mirar si ha cambiado', from: 'De dónde salen las preguntas',
    one: 'pregunta', many: 'preguntas', open: 'Abrir', same: 'Nada ha cambiado en los originales', changedToast: (n: number) => (n === 1 ? 'Un original ha cambiado: mira sus correcciones' : `${n} originales han cambiado: mira sus correcciones`) },
  en: { ok: 'up to date', changed: 'has changed', away: 'its app is not open', gone: 'no longer exists', look: 'See if it has changed', from: 'Where the questions come from',
    one: 'question', many: 'questions', open: 'Open', same: 'Nothing has changed in the originals', changedToast: (n: number) => (n === 1 ? 'One original has changed: see its corrections' : `${n} originals have changed: see their corrections`) },
};
export const originsCopy = () => COPY[familyLanguage()];

export interface Origins { list: Origin[]; busy: boolean; look: () => Promise<number>; of: (questionId: string) => Origin | undefined }

/** The originals the questions of a subject came from. Opening the subject lists them; `look` reads them again. */
export function useOrigins(subjectId: string | undefined, enabled: boolean): Origins {
  const [list, setList] = useState<Origin[]>([]);
  const [busy, setBusy] = useState(false);
  const ask = useCallback(async (look: boolean) => {
    if (!subjectId || !enabled) return [];
    const { origins } = await hoardJson<{ origins: Origin[] }>('/study/origins', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ subject: serverIdFor('subject', subjectId), look, ids: true }) });
    setList(origins);
    return origins;
  }, [subjectId, enabled]);
  useEffect(() => { setList([]); ask(false).catch(() => { /* the subject is not on the server yet */ }); }, [ask]);
  return {
    list, busy,
    look: async () => { setBusy(true); try { return (await ask(true)).filter((o) => o.state === 'changed').length; } finally { setBusy(false); } },
    of: (id) => list.find((o) => o.questionIds.some((q) => localIdsFor('question', q).includes(id))),
  };
}

const APP = (id: string) => (id ? `${id[0].toUpperCase()}${id.slice(1)}` : '');

/** Opens the original in its app. */
export function openOrigin(uri: string) {
  const gestures = (window as unknown as { hoardGestures?: { openThing?: (thing: { uri: string }) => void } }).hoardGestures;
  if (uri.startsWith('hoard://')) gestures?.openThing?.({ uri });
}

export function OriginName({ origin }: { origin: Origin }) {
  const copy = originsCopy();
  return (
    <span title={origin.uri}>
      {origin.uri.startsWith('hoard://') ? <button type="button" className="enlace" data-hoard-thing={origin.uri} data-hoard-title={origin.title} onClick={() => openOrigin(origin.uri)}>{origin.title}</button> : origin.title}
      <span className={origin.state === 'ok' ? 'text-ink-500' : 'text-aviso'}>{origin.app ? `, ${APP(origin.app)}` : ''}, {copy[origin.state]}</span>
    </span>
  );
}

export function OriginsList({ origins, onLooked }: { origins: Origins; onLooked: (changed: number) => void }) {
  const copy = originsCopy();
  if (!origins.list.length) return null;
  return (
    <section className="tramo">
      <div className="flex items-center"><h2 className="h-crece px-3 text-xs text-ink-500 font-medium">{copy.from}</h2>
        <button type="button" className="h-btn h-btn-0 h-btn-s mr-2" disabled={origins.busy} onClick={() => void origins.look().then(onLooked)}><Icon n="sync" size={14} />{copy.look}</button></div>
      {origins.list.map((o) => (
        <div key={o.uri + o.how} className="linea"><Icon n="link" className="text-ink-500" /><span className="h-crece truncate"><OriginName origin={o} /></span><span className="text-ink-500">{o.questions} {o.questions === 1 ? copy.one : copy.many}</span></div>
      ))}
    </section>
  );
}
