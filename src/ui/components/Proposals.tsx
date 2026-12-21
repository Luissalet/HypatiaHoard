import type { Origin } from './Origins';
import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { syncNow, serverIdFor, localIdsFor } from '@/data/hoardSync';
import { familyAddress } from './FamilyAddress';
import type { Question } from '@/domain/models';

export interface Change {
  id: string; op: 'set' | 'insert' | 'delete' | 'call'; path: string; label: string; reason: string; status: 'pending' | 'kept' | 'discarded' | 'stale';
  before: unknown; after: unknown; anchor: { quote: string } | null; stale_reason: string | null;
}
interface Proposal { id: string; agent: string; request: string; summary: string; status: string; counts: { total: number; pending: number; kept: number; discarded: number }; changes: Change[]; fresh?: boolean }
interface ProposalStore {
  proposals: Proposal[]; changes: Change[]; pending: Change[]; current: string; busy: boolean; error: string;
  subscribe: (fn: () => void) => () => void;
  decide: (body: { keep?: string[]; discard?: string[] }) => Promise<unknown>;
  undo: () => Promise<unknown>;
  select: (id: string, options?: { quiet?: boolean }) => void;
}
type Piece = { type: 'same' | 'del' | 'ins'; text: string; change?: Change };
interface ProposalsApi { store: (uri: string) => ProposalStore; segments: (text: string, changes: Change[]) => Piece[]; words: (before: string, after: string) => Piece[] }

const SCRIPT = '/api/family/proposals.js';
let loading: Promise<ProposalsApi> | null = null;
let api: ProposalsApi | null = null;

/** The shared store of the family, loaded once from the local server. */
function loadProposals(): Promise<ProposalsApi> {
  loading ??= import(/* @vite-ignore */ new URL(SCRIPT, window.location.origin).href)
    .then((m) => (api = m.default as ProposalsApi))
    .catch((error) => { loading = null; throw error; });
  return loading;
}

export interface SubjectChanges {
  proposals: Proposal[]; busy: boolean; error: string;
  /** Waiting changes of one thing: `questions/<id>`, `topics/<id>`. */
  at: (list: 'questions' | 'topics' | 'concepts', localId: string) => Change[];
  /** Questions an agent wants to add. */
  added: Change[];
  keep: (ids: string[]) => void; discard: (ids: string[]) => void; undo: () => void; select: (change: Change) => void;
}

const KIND = { questions: 'question', topics: 'topic', concepts: 'keyConcept' } as const;

/** What agents propose for a subject. What is kept arrives through the ordinary sync. `onSelect` hears J, K and the shared panel. */
export function useSubjectChanges(subjectId: string | undefined, enabled: boolean, onSelect: (questionId: string) => void): SubjectChanges {
  const uri = subjectId ? familyAddress('subject', serverIdFor('subject', subjectId)) : '';
  const [store, setStore] = useState<ProposalStore | null>(null);
  const [turn, setTurn] = useState(0);
  const heard = useRef(onSelect);
  heard.current = onSelect;
  useEffect(() => {
    if (!enabled || !uri) return;
    let off = () => {};
    let gone = false;
    loadProposals().then((loaded) => {
      if (gone) return;
      const made = loaded.store(uri);
      setStore(made);
      off = made.subscribe(() => setTurn((n) => n + 1));
    }).catch(() => { /* an older server: the subject works as always */ });
    const applied = () => { void syncNow(); };
    const selected = (event: Event) => {
      const path = (event as CustomEvent<{ change: Change }>).detail?.change?.path?.split('/') ?? [];
      if (path[0] === 'questions') heard.current(localIdsFor('question', path[1])[0] ?? path[1]);
    };
    document.addEventListener('hoard-proposal-applied', applied);
    document.addEventListener('hoard-proposal-select', selected);
    return () => { gone = true; off(); document.removeEventListener('hoard-proposal-applied', applied); document.removeEventListener('hoard-proposal-select', selected); };
  }, [uri, enabled]);
  return useMemo(() => {
    const waiting = (store?.changes ?? []).filter((c) => c.status === 'pending' || c.status === 'stale');
    return {
      proposals: (store?.proposals ?? []).filter((p) => p.changes.length && (p.status === 'open' || p.status === 'ready' || p.fresh)),
      busy: !!store?.busy, error: store?.error ?? '',
      at: (list, id) => { const place = `${list}/${serverIdFor(KIND[list], id)}`; return waiting.filter((c) => c.path === place || c.path.startsWith(`${place}/`)); },
      added: waiting.filter((c) => c.op === 'insert' && /^questions\/[^/]+$/.test(c.path)),
      keep: (ids) => void store?.decide({ keep: ids }), discard: (ids) => void store?.decide({ discard: ids }), undo: () => void store?.undo(),
      select: (change) => store?.select(change.id, { quiet: true }),
    };
  }, [store, turn]);
}

/** Who proposes what, how much is left, and the decisions over all of it. */
export function ProposalsBar({ changes, origins = [] }: { changes: SubjectChanges; origins?: Origin[] }) {
  return (
    <>
      {changes.proposals.map((p) => {
        const from = origins.find((o) => o.proposal === p.id);
        const left = p.changes.filter((c) => c.status === 'pending').map((c) => c.id);
        return (
          <div key={p.id} className="h-aviso" role="status">
            <span className="h-crece">
              <b className="font-semibold">{from ? `«${from.title}» ha cambiado` : <>{p.agent ? `${p.agent[0].toUpperCase()}${p.agent.slice(1)}` : 'Un agente'} propone {p.counts.total} {p.counts.total === 1 ? 'cambio' : 'cambios'}</>}</b>
              {left.length !== p.counts.total && `, ${left.length ? `quedan ${left.length}` : 'ya decididos'}`}
              {(p.summary || p.request) && <span className="solo-ancho text-ink-300">. {p.summary || p.request}</span>}
              {changes.error && <span className="text-rose-400">. {changes.error}</span>}
            </span>
            {left.length > 0 && <button type="button" className="h-btn h-btn-s" disabled={changes.busy} onClick={() => changes.keep(left)}>Conservar todo</button>}
            {left.length > 0 && <button type="button" className="h-btn h-btn-0 h-btn-s" disabled={changes.busy} onClick={() => changes.discard(left)}>Descartar todo</button>}
            {p.counts.kept + p.counts.discarded > 0 && <button type="button" className="h-btn h-btn-0 h-btn-s" disabled={changes.busy} onClick={changes.undo}>Deshacer</button>}
          </div>
        );
      })}
    </>
  );
}

const WHY: Record<string, string> = { changed: 'Ha cambiado después de la propuesta', gone: 'Ya no existe', ambiguous: 'El texto aparece en varios sitios', already: 'Ya está así', dependency: 'Depende de un cambio que ya no encaja' };

/** Keep or discard, with the reason the agent gave. */
export function Decide({ list, changes }: { list: Change[]; changes: SubjectChanges }) {
  const pending = list.filter((c) => c.status === 'pending').map((c) => c.id);
  const reasons = [...new Set(list.map((c) => c.reason).filter(Boolean))];
  const stale = list.find((c) => c.status === 'stale');
  return (
    <div className="decidir">
      {reasons.map((r) => <p key={r}>{r}</p>)}
      {stale && <p className="text-rose-400">{WHY[stale.stale_reason ?? ''] ?? 'Ya no encaja'}</p>}
      {pending.length > 0 && (
        <div className="flex gap-2">
          <button type="button" className="h-btn" disabled={changes.busy} onClick={() => changes.keep(pending)}>Conservar <kbd className="h-tecl">A</kbd></button>
          <button type="button" className="h-btn h-btn-0" disabled={changes.busy} onClick={() => changes.discard(pending)}>Descartar <kbd className="h-tecl">X</kbd></button>
        </div>
      )}
    </div>
  );
}

/** A text with what goes struck through and what comes beside it. */
export function Marked({ text, changes }: { text: string; changes: Change[] }) {
  if (!api || !changes.length) return <>{text}</>;
  const whole = changes.length === 1 && !changes[0].anchor && typeof changes[0].after === 'string';
  const { words, segments } = api;
  // a sentence put in place of another shows the words that differ, not both sentences
  const pieces = whole ? words(text, changes[0].after as string) : segments(text, changes).flatMap((p, i, all) => {
    const next = all[i + 1], before = all[i - 1];
    if (p.type === 'del' && next?.type === 'ins' && next.change === p.change) return words(p.text, next.text);
    return p.type === 'ins' && before?.type === 'del' && before.change === p.change ? [] : [p];
  });
  return <>{pieces.map((p, i) => p.type === 'same' ? <Fragment key={i}>{p.text}</Fragment> : p.type === 'del' ? <del key={i}>{p.text}</del> : <ins key={i}>{p.text}</ins>)}</>;
}

const FIELD: Record<string, string> = { prompt: 'Enunciado', modelAnswer: 'Respuesta', explanation: 'Explicación', clozeText: 'Texto', numericAnswer: 'Resultado', notes: 'Nota', options: 'Opciones', correctOptionIds: 'Correcta', tags: 'Etiquetas', keywords: 'Palabras clave', difficulty: 'Dificultad', blanks: 'Huecos', topicId: 'Tema', starred: 'Marcada', type: 'Tipo' };

function plain(value: unknown, question: Question | null, topics: Record<string, string>, field: string): string {
  if (value === null || value === undefined) return '';
  if (field === 'topicId') return topics[String(value)] ?? 'tema nuevo';
  if (field === 'correctOptionIds' && Array.isArray(value)) return value.map((id) => question?.options?.find((o) => o.id === id)?.text ?? id).join(', ');
  if (Array.isArray(value)) return value.map((v) => (v && typeof v === 'object' ? (v as { text?: string; accepted?: string[] }).text ?? (v as { accepted?: string[] }).accepted?.join(' / ') ?? '' : String(v))).join('\n');
  if (typeof value === 'object') return (value as { text?: string }).text ?? '';
  return value === true ? 'sí' : value === false ? 'no' : String(value);
}

/** The fields of a question an agent wants to change, each with its before and after. */
export function QuestionChanges({ question, list, topics }: { question: Question; list: Change[]; topics: Record<string, string> }) {
  const fields = [...new Set(list.filter((c) => c.op !== 'delete' || c.path.split('/').length > 2).map((c) => c.path.split('/')[2]).filter(Boolean))];
  return (
    <>
      {fields.map((field) => {
        const mine = list.filter((c) => c.path.split('/')[2] === field);
        const now = (question as unknown as Record<string, unknown>)[field];
        const inText = typeof now === 'string' && mine.every((c) => c.path.split('/').length === 3) && field !== 'topicId';
        return (
          <section key={field} className="cambio"><h3>{FIELD[field] ?? field}</h3>
            {inText ? <div className="whitespace-pre-wrap"><Marked text={now} changes={mine} /></div>
              : mine.map((c) => <div key={c.id} className="whitespace-pre-wrap">{plain(c.before, question, topics, field) && <del>{plain(c.before, question, topics, field)}</del>} {c.op !== 'delete' && <ins>{plain(c.after, question, topics, field)}</ins>}</div>)}
          </section>
        );
      })}
    </>
  );
}
