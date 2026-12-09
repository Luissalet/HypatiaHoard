import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { hoardJson } from '@/data/hoardClient';
import { openFamilyAddress } from '@/data/familyOpen';

export interface FamilyItem {
  uri: string;
  locator: string | null;
  title: string;
  app: string;
  snippet: string;
}

const copy = {
  es: { loading: 'Buscando en la memoria central…', unavailable: 'La memoria central no responde.',
        empty: 'Ningún resultado en la memoria central.', address: 'Dirección de la familia', retry: 'Reintentar', untitled: 'Sin título',
        subject: 'Asignatura de destino', select: 'Elige una asignatura', open: 'Abrir original',
        add: 'Añadir extracto', adding: 'Añadiendo…', added: 'Extracto añadido al cuaderno.',
        openSource: 'Abrir fuente', openError: 'No se ha podido abrir el original.',
        addError: 'No se ha podido añadir el extracto.', addDocument: 'Añadir texto del documento',
        documentAdded: 'Texto añadido al cuaderno.', noText: 'El documento aún no tiene texto extraído.',
        documentError: 'No se ha podido leer el documento.' },
  en: { loading: 'Searching central memory…', unavailable: 'Central memory is unavailable.',
        empty: 'No results in central memory.', address: 'Family address', retry: 'Try again', untitled: 'Untitled',
        subject: 'Destination subject', select: 'Choose a subject', open: 'Open original',
        add: 'Add excerpt', adding: 'Adding…', added: 'Excerpt added to the notebook.',
        openSource: 'Open source', openError: 'The original could not be opened.',
        addError: 'The excerpt could not be added.', addDocument: 'Add document text',
        documentAdded: 'Document text added to the notebook.', noText: 'The document has no extracted text yet.',
        documentError: 'The document could not be read.' },
};

function FamilyResult({ item, subject, labels }: {
  item: FamilyItem;
  subject: string;
  labels: typeof copy.es;
}) {
  const title = item.title === item.uri ? labels.untitled : item.title;
  const [adding, setAdding] = useState<'excerpt' | 'document'>();
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState<{ sourceId: string; subject: string }>();
  const [savedDocument, setSavedDocument] = useState<{ sourceId: string; subject: string }>();
  const document = item.uri.toLowerCase().startsWith('hoard://kafka/document/');

  async function addDocument() {
    setAdding('document');
    setError('');
    try {
      const result = await hoardJson<{ status: string; sourceId?: string }>('/notebook/library/family/document', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ subject, uri: item.uri }),
      });
      if (result.sourceId) setSavedDocument({ sourceId: result.sourceId, subject });
      else setError(result.status === 'no_text' ? labels.noText : labels.documentError);
    } catch {
      setError(labels.documentError);
    } finally {
      setAdding(undefined);
    }
  }

  async function add() {
    setAdding('excerpt');
    setError('');
    try {
      const result = await hoardJson<{ sourceId: string }>('/notebook/library/family/excerpt', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ subject, uri: item.uri, locator: item.locator, title, excerpt: item.snippet }),
      });
      setSaved({ sourceId: result.sourceId, subject });
    } catch {
      setError(labels.addError);
    } finally {
      setAdding(undefined);
    }
  }

  async function open() {
    setOpening(true);
    setError('');
    try {
      await openFamilyAddress(item.uri, item.locator);
    } catch {
      setError(labels.openError);
    } finally {
      setOpening(false);
    }
  }

  return (
    <li className="px-2 py-3">
      <p className="break-words text-sm font-medium text-ink-100">{title}</p>
      <p className="text-xs text-ink-300">{item.app}</p>
      {item.snippet && <p className="mt-1 break-words text-sm text-ink-300">{item.snippet}</p>}
      <div className="mt-1 flex flex-wrap gap-x-3">
        <button type="button" disabled={opening} onClick={() => { void open(); }}
          className="py-2 text-sm text-ink-300 underline disabled:opacity-70">{labels.open}</button>
        {document && savedDocument?.subject !== subject && (
          <button type="button" disabled={!subject || !!adding} onClick={() => { void addDocument(); }}
            className="py-2 text-sm text-amber-400 underline disabled:opacity-70">
            {adding === 'document' ? labels.adding : labels.addDocument}
          </button>
        )}
        {item.snippet && saved?.subject !== subject && (
          <button type="button" disabled={!subject || !!adding} onClick={() => { void add(); }}
            className="py-2 text-sm text-amber-400 underline disabled:opacity-70">{adding === 'excerpt' ? labels.adding : labels.add}</button>
        )}
      </div>
      {saved && saved.subject === subject && (
        <p role="status" className="text-sm text-ink-300">
          {labels.added}{' '}
          <Link to={`/open/source/${encodeURIComponent(saved.sourceId)}`} className="text-amber-400 underline">
            {labels.openSource}
          </Link>
        </p>
      )}
      {savedDocument && savedDocument.subject === subject && (
        <p role="status" className="text-sm text-ink-300">
          {labels.documentAdded}{' '}
          <Link to={`/open/source/${encodeURIComponent(savedDocument.sourceId)}`} className="text-amber-400 underline">
            {labels.openSource}
          </Link>
        </p>
      )}
      {error && <p role="alert" className="text-sm text-ink-300">{error}</p>}
    </li>
  );
}

export function FamilyResults({ items, subject, english }: { items: FamilyItem[]; subject: string; english: boolean }) {
  const labels = english ? copy.en : copy.es;
  return (
    <ul className="mt-1 divide-y divide-ink-700">
      {items.map((item) => <FamilyResult key={item.uri} item={item} subject={subject} labels={labels} />)}
    </ul>
  );
}

export function FamilyLibrarySearch({ query, subjects, english }: {
  query: string;
  subjects: { id: string; name: string }[];
  english: boolean;
}) {
  const labels = english ? copy.en : copy.es;
  const [targetSubject, setTargetSubject] = useState('');
  const subject = targetSubject || (subjects.length === 1 ? subjects[0].id : '');
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ request: string; items: FamilyItem[] | null }>();
  const addressApp = /^hoard:\/\/([^/\s]+)\/[^/\s]+\/\S+$/i.exec(query)?.[1];
  const request = JSON.stringify([query, attempt]);
  const items = addressApp
    ? [{ uri: query, app: addressApp, title: labels.address, locator: null, snippet: '' }]
    : result?.request === request ? result.items : undefined;

  useEffect(() => {
    if (addressApp) return;
    const controller = new AbortController();
    const params = new URLSearchParams({ q: query });
    const timer = window.setTimeout(() => {
      void hoardJson<{ available: boolean; items: FamilyItem[] }>(`/notebook/library/family?${params}`, { signal: controller.signal })
        .then(({ available, items }) => {
          if (!controller.signal.aborted) setResult({ request, items: available ? items : null });
        })
        .catch(() => {
          if (!controller.signal.aborted) setResult({ request, items: null });
        });
    }, 350);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [addressApp, query, request]);

  return (
    <div lang={english ? 'en' : 'es'} className="mt-1 rounded-xl border border-ink-700 bg-ink-800 p-3">
      {items === undefined && <p role="status" className="text-sm text-ink-300">{labels.loading}</p>}
      {items === null && (
        <div className="flex flex-wrap items-center gap-x-3">
          <p role="alert" className="text-sm text-ink-300">{labels.unavailable}</p>
          <button type="button" onClick={() => setAttempt((n) => n + 1)}
            className="py-2 text-sm text-amber-400 underline">{labels.retry}</button>
        </div>
      )}
      {items?.length === 0 && <p role="status" className="text-sm text-ink-300">{labels.empty}</p>}
      {!!items?.length && (
        <>
          <label className="block text-sm text-ink-300">
            {labels.subject}
            <select value={subject} onChange={(event) => setTargetSubject(event.target.value)}
              className="mt-1 block w-full max-w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ink-100 sm:w-auto">
              <option value="">{labels.select}</option>
              {subjects.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <FamilyResults items={items} subject={subject} english={english} />
        </>
      )}
    </div>
  );
}
