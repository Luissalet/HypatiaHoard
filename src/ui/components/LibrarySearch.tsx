import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { hoardJson } from '@/data/hoardClient';
import { FamilyResults, type FamilyItem } from './FamilyLibrarySearch';
import { PassageBookmarkForm } from './PassageBookmarks';

interface Passage {
  chunkId: number;
  sourceId: string;
  subjectId: string;
  subjectName: string;
  title: string | null;
  filename: string;
  page: number | null;
  heading: string | null;
  snippet: string;
}

interface SearchResult {
  request: string;
  passages: Passage[] | null;
}

const copy = {
  es: { subject: 'Filtrar por asignatura', all: 'Todas las asignaturas', loading: 'Buscando en el cuaderno…',
        empty: 'Ningún pasaje coincide con la búsqueda.', failed: 'No se ha podido buscar en el cuaderno.',
        retry: 'Reintentar', page: 'pág.', create: 'Crear tarjeta', prompt: 'Pregunta', answer: 'Respuesta',
        fallbackAnswer: 'Usar el texto del pasaje', save: 'Guardar tarjeta', saving: 'Guardando…',
        cancel: 'Cancelar', saved: 'Tarjeta añadida al repaso.', existing: 'La tarjeta ya estaba en el banco.',
        open: 'Abrir tarjeta', cardFailed: 'No se ha podido guardar la tarjeta.',
        related: 'Ver relacionados', relatedLoading: 'Buscando material relacionado…',
        relatedError: 'No se ha podido consultar el material relacionado.', relatedEmpty: 'No hay material relacionado.' },
  en: { subject: 'Filter by subject', all: 'All subjects', loading: 'Searching the notebook…',
        empty: 'No passages match your search.', failed: 'The notebook search failed.',
        retry: 'Try again', page: 'p.', create: 'Create card', prompt: 'Question', answer: 'Answer',
        fallbackAnswer: 'Use the passage text', save: 'Save card', saving: 'Saving…',
        cancel: 'Cancel', saved: 'Card added to review.', existing: 'This card is already in your bank.',
        open: 'Open card', cardFailed: 'The card could not be saved.',
        related: 'Find related materials', relatedLoading: 'Looking up related materials…',
        relatedError: 'Related materials could not be loaded.', relatedEmpty: 'No related materials found.' },
};

function PassageCardForm({ passage, labels, onCancel }: {
  passage: Passage;
  labels: typeof copy.es;
  onCancel: () => void;
}) {
  const [prompt, setPrompt] = useState('');
  const [answer, setAnswer] = useState('');
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const [created, setCreated] = useState<{ questionId: string; existing: boolean }>();

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || !prompt.trim()) return;
    setSaving(true);
    setFailed(false);
    try {
      const result = await hoardJson<{ questionId: string; existing: boolean }>('/notebook/library/passage-card', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_id: passage.sourceId, chunk_id: passage.chunkId, prompt, answer }),
      });
      const { syncNow } = await import('@/data/hoardSync');
      void syncNow();
      setCreated(result);
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }

  if (created) return (
    <div role="status" className="flex flex-wrap gap-3 px-2 pb-3 text-sm text-ink-300">
      <span>{created.existing ? labels.existing : labels.saved}</span>
      <Link to={`/open/question/${encodeURIComponent(created.questionId)}`} className="text-amber-400 underline">
        {labels.open}
      </Link>
    </div>
  );

  const fieldClass = 'mt-1 w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ink-100';
  return (
    <form onSubmit={save} className="space-y-3 px-2 pb-3">
      <label className="block text-sm text-ink-300">
        {labels.prompt}
        <input required value={prompt} onChange={(event) => setPrompt(event.target.value)} className={fieldClass} />
      </label>
      <label className="block text-sm text-ink-300">
        {labels.answer}
        <textarea value={answer} onChange={(event) => setAnswer(event.target.value)}
          placeholder={labels.fallbackAnswer} rows={2} className={fieldClass} />
      </label>
      {failed && <p role="alert" className="text-sm text-ink-300">{labels.cardFailed}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={saving} className="rounded-lg bg-amber-400 px-3 py-2 text-sm font-medium text-ink-950 disabled:opacity-70">
          {saving ? labels.saving : labels.save}
        </button>
        <button type="button" onClick={onCancel} className="rounded-lg px-3 py-2 text-sm text-ink-300 hover:bg-ink-700">
          {labels.cancel}
        </button>
      </div>
    </form>
  );
}

function PassageRelated({ passage, english, onClose }: { passage: Passage; english: boolean; onClose: () => void }) {
  const labels = english ? copy.en : copy.es;
  const [attempt, setAttempt] = useState(0);
  const [items, setItems] = useState<FamilyItem[] | null>();
  const { sourceId, chunkId } = passage;

  useEffect(() => {
    const controller = new AbortController();
    void hoardJson<{ available: boolean; items: FamilyItem[] }>('/notebook/library/passage/related', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_id: sourceId, chunk_id: chunkId }),
      signal: controller.signal,
    }).then(({ available, items }) => {
      if (!controller.signal.aborted) setItems(available ? items : null);
    }).catch(() => {
      if (!controller.signal.aborted) setItems(null);
    });
    return () => controller.abort();
  }, [sourceId, chunkId, attempt]);

  return (
    <div className="px-2 pb-2">
      <button type="button" onClick={onClose} className="py-2 text-sm text-ink-300 underline">
        {english ? 'Hide related materials' : 'Ocultar relacionados'}
      </button>
      {items === undefined && <p role="status" className="text-sm text-ink-300">{labels.relatedLoading}</p>}
      {items === null && (
        <div className="flex flex-wrap items-center gap-x-3">
          <p role="alert" className="text-sm text-ink-300">{labels.relatedError}</p>
          <button type="button" onClick={() => { setItems(undefined); setAttempt((n) => n + 1); }}
            className="py-2 text-sm text-amber-400 underline">{labels.retry}</button>
        </div>
      )}
      {items?.length === 0 && <p role="status" className="text-sm text-ink-300">{labels.relatedEmpty}</p>}
      {!!items?.length && <FamilyResults items={items} subject={passage.subjectId} english={english} />}
    </div>
  );
}

export function LibrarySearch({ query, subjects, english }: {
  query: string;
  subjects: { id: string; name: string }[];
  english: boolean;
}) {
  const labels = english ? copy.en : copy.es;
  const [subject, setSubject] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [editing, setEditing] = useState<{ chunkId: number; action: 'card' | 'bookmark' }>();
  const [relatedChunk, setRelatedChunk] = useState<number>();
  const [result, setResult] = useState<SearchResult>();
  const request = JSON.stringify([query, subject, attempt]);
  const passages = result?.request === request ? result.passages : undefined;

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ q: query });
    if (subject) params.set('subject', subject);
    const timer = window.setTimeout(() => {
      void hoardJson<{ passages: Passage[] }>(`/notebook/library/search?${params}`, { signal: controller.signal })
        .then(({ passages }) => {
          if (!controller.signal.aborted) setResult({ request, passages });
        })
        .catch(() => {
          if (!controller.signal.aborted) setResult({ request, passages: null });
        });
    }, 250);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, subject, request]);

  return (
    <div lang={english ? 'en' : 'es'} className="bg-ink-800 border border-ink-700 rounded-xl mt-1 p-3">
      <select aria-label={labels.subject} value={subject} onChange={(event) => setSubject(event.target.value)}
        className="w-full sm:w-auto max-w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ink-100">
        <option value="">{labels.all}</option>
        {subjects.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
      </select>
      <div aria-busy={passages === undefined}>
        {passages === undefined && <p role="status" className="px-1 py-3 text-sm text-ink-300">{labels.loading}</p>}
        {passages === null && (
          <div className="flex flex-wrap items-center gap-x-3 px-1 py-2">
            <p role="alert" className="text-sm text-ink-300">{labels.failed}</p>
            <button type="button" className="py-2 text-sm text-amber-400 underline"
              onClick={() => setAttempt((previous) => previous + 1)}>{labels.retry}</button>
          </div>
        )}
        {passages?.length === 0 && <p role="status" className="px-1 py-3 text-sm text-ink-300">{labels.empty}</p>}
        {!!passages?.length && (
          <ul className="mt-2 divide-y divide-ink-700">
            {passages.map((passage) => (
              <li key={passage.chunkId}>
                <Link to={`/open/source/${encodeURIComponent(passage.sourceId)}?chunk=${passage.chunkId}`}
                  className="block rounded-md px-2 py-3 hover:bg-ink-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-500">
                  <span className="block break-words text-sm font-medium text-ink-100">{passage.title || passage.filename}</span>
                  <span className="block break-words text-xs text-ink-300">
                    {[passage.subjectName, passage.page && `${labels.page} ${passage.page}`, passage.heading].filter(Boolean).join(' · ')}
                  </span>
                  <span className="mt-1 block break-words text-sm text-ink-300">{passage.snippet}</span>
                </Link>
                {editing?.chunkId === passage.chunkId ? (
                  editing.action === 'card' ? (
                    <PassageCardForm passage={passage} labels={labels} onCancel={() => setEditing(undefined)} />
                  ) : (
                    <PassageBookmarkForm sourceId={passage.sourceId} chunkId={passage.chunkId} english={english}
                      onCancel={() => setEditing(undefined)} />
                  )
                ) : (
                  <div className="mb-1 flex flex-wrap gap-x-1">
                    <button type="button" onClick={() => setEditing({ chunkId: passage.chunkId, action: 'card' })}
                      className="rounded-md px-2 py-2 text-sm text-amber-400 hover:bg-ink-700">
                      {labels.create}
                    </button>
                    <button type="button" onClick={() => setEditing({ chunkId: passage.chunkId, action: 'bookmark' })}
                      className="rounded-md px-2 py-2 text-sm text-ink-300 hover:bg-ink-700">
                      {english ? 'Save passage' : 'Guardar pasaje'}
                    </button>
                    {relatedChunk !== passage.chunkId && (
                      <button type="button" onClick={() => setRelatedChunk(passage.chunkId)}
                        className="rounded-md px-2 py-2 text-sm text-ink-300 hover:bg-ink-700">
                        {labels.related}
                      </button>
                    )}
                  </div>
                )}
                {relatedChunk === passage.chunkId && <PassageRelated passage={passage} english={english}
                  onClose={() => setRelatedChunk(undefined)} />}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
