import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { hoardJson } from '@/data/hoardClient';

interface Bookmark {
  id: string;
  sourceId: string;
  chunkId: number | null;
  title: string;
  subjectName: string | null;
  page: number | null;
  snippet: string;
  note: string;
}

const copy = {
  es: { save: 'Guardar pasaje', note: 'Nota opcional', saved: 'Pasaje guardado.', cancel: 'Cancelar',
        load: 'Cargando pasajes guardados…', loadError: 'No se han podido cargar los pasajes guardados.',
        saveError: 'No se ha podido guardar el pasaje.', removeError: 'No se ha podido quitar el pasaje.',
        empty: 'Guarda un pasaje desde los resultados de búsqueda.', retry: 'Reintentar',
        remove: 'Quitar de guardados', unavailable: 'El pasaje original ya no está disponible.' },
  en: { save: 'Save passage', note: 'Optional note', saved: 'Passage saved.', cancel: 'Cancel',
        load: 'Loading saved passages…', loadError: 'Saved passages could not be loaded.',
        saveError: 'The passage could not be saved.', removeError: 'The passage could not be removed.',
        empty: 'Save a passage from the search results.', retry: 'Try again',
        remove: 'Remove from saved', unavailable: 'The original passage is no longer available.' },
};
const path = '/notebook/library/bookmarks';

export function PassageBookmarkForm({ sourceId, chunkId, english, onCancel }: {
  sourceId: string;
  chunkId: number;
  english: boolean;
  onCancel: () => void;
}) {
  const labels = english ? copy.en : copy.es;
  const [note, setNote] = useState('');
  const [state, setState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState('saving');
    try {
      await hoardJson(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_id: sourceId, chunk_id: chunkId, note }),
      });
      setState('saved');
    } catch {
      setState('error');
    }
  }

  if (state === 'saved') return <p role="status" className="px-2 pb-3 text-sm text-ink-300">{labels.saved}</p>;
  return (
    <form onSubmit={save} className="px-2 pb-3">
      <label className="block text-sm text-ink-300">
        {labels.note}
        <input value={note} onChange={(event) => setNote(event.target.value)} maxLength={2000}
          className="mt-1 w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ink-100" />
      </label>
      {state === 'error' && <p role="alert" className="pt-2 text-sm text-ink-300">{labels.saveError}</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="submit" disabled={state === 'saving'}
          className="rounded-lg bg-amber-400 px-3 py-2 text-sm font-medium text-ink-950 disabled:opacity-70">{labels.save}</button>
        <button type="button" onClick={onCancel} className="rounded-lg px-3 py-2 text-sm text-ink-300 hover:bg-ink-700">{labels.cancel}</button>
      </div>
    </form>
  );
}

export function PassageBookmarks({ english }: { english: boolean }) {
  const labels = english ? copy.en : copy.es;
  const [attempt, setAttempt] = useState(0);
  const [bookmarks, setBookmarks] = useState<Bookmark[] | null>();
  const [removeError, setRemoveError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void hoardJson<{ bookmarks: Bookmark[] }>(path, { signal: controller.signal })
      .then(({ bookmarks }) => {
        if (!controller.signal.aborted) setBookmarks(bookmarks);
      })
      .catch(() => {
        if (!controller.signal.aborted) setBookmarks(null);
      });
    return () => controller.abort();
  }, [attempt]);

  async function remove(id: string) {
    setRemoveError(false);
    try {
      await hoardJson(`${path}/${encodeURIComponent(id)}`, { method: 'DELETE' });
      setBookmarks((previous) => previous?.filter((item) => item.id !== id));
    } catch {
      setRemoveError(true);
    }
  }

  return (
    <div lang={english ? 'en' : 'es'} className="rounded-xl border border-ink-700 bg-ink-800 p-3 text-sm text-ink-300">
      {bookmarks === undefined && <p role="status">{labels.load}</p>}
      {bookmarks === null && (
        <div className="flex flex-wrap items-center gap-2">
          <p role="alert">{labels.loadError}</p>
          <button type="button" onClick={() => { setBookmarks(undefined); setAttempt((n) => n + 1); }}
            className="px-2 py-1 text-amber-400 underline">{labels.retry}</button>
        </div>
      )}
      {bookmarks?.length === 0 && <p>{labels.empty}</p>}
      {removeError && <p role="alert">{labels.removeError}</p>}
      {!!bookmarks?.length && (
        <ul className="divide-y divide-ink-700">
          {bookmarks.map((item) => (
            <li key={item.id} className="py-2">
              {item.chunkId === null ? (
                <p className="break-words font-medium text-ink-100">{item.title}</p>
              ) : (
                <Link to={`/open/source/${encodeURIComponent(item.sourceId)}?chunk=${item.chunkId}`}
                  className="block break-words font-medium text-ink-100 underline decoration-amber-500">{item.title}</Link>
              )}
              {item.subjectName && <p className="break-words text-xs">{item.subjectName}</p>}
              {item.chunkId === null && <p role="status" className="mt-1 text-xs">{labels.unavailable}</p>}
              <p className="mt-1 break-words">{item.snippet}</p>
              {item.note && <p className="mt-1 whitespace-pre-wrap break-words">{item.note}</p>}
              <button type="button" onClick={() => { void remove(item.id); }}
                className="mt-1 rounded-md py-2 text-xs underline hover:text-ink-100">{labels.remove}</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
