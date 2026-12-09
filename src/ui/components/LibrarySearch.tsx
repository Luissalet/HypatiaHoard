import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { hoardJson } from '@/data/hoardClient';

interface Passage {
  chunkId: number;
  sourceId: string;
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
        retry: 'Reintentar', page: 'pág.' },
  en: { subject: 'Filter by subject', all: 'All subjects', loading: 'Searching the notebook…',
        empty: 'No passages match your search.', failed: 'The notebook search failed.',
        retry: 'Try again', page: 'p.' },
};

export function LibrarySearch({ query, subjects, english }: {
  query: string;
  subjects: { id: string; name: string }[];
  english: boolean;
}) {
  const labels = english ? copy.en : copy.es;
  const [subject, setSubject] = useState('');
  const [attempt, setAttempt] = useState(0);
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
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
