import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { hoardJson } from '@/data/hoardClient';
import { openFamilyAddress } from '@/data/familyOpen';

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
        remove: 'Quitar de guardados', unavailable: 'El pasaje original ya no está disponible.',
        collect: 'Reunir pasajes', title: 'Título de la fuente', destination: 'Asignatura de destino',
        choose: 'Elige una asignatura', create: 'Crear fuente', creating: 'Creando fuente…',
        created: 'Fuente creada.', open: 'Abrir fuente', collectError: 'No se ha podido crear la fuente.',
        archive: 'Archivar pasajes', archiveTitle: 'Título del documento', archiving: 'Archivando…',
        archived: 'Pasajes archivados.', openArchive: 'Abrir documento', opening: 'Abriendo…',
        archiveError: 'No se han podido archivar los pasajes.', openError: 'No se ha podido abrir el documento.' },
  en: { save: 'Save passage', note: 'Optional note', saved: 'Passage saved.', cancel: 'Cancel',
        load: 'Loading saved passages…', loadError: 'Saved passages could not be loaded.',
        saveError: 'The passage could not be saved.', removeError: 'The passage could not be removed.',
        empty: 'Save a passage from the search results.', retry: 'Try again',
        remove: 'Remove from saved', unavailable: 'The original passage is no longer available.',
        collect: 'Collect passages', title: 'Source title', destination: 'Destination subject',
        choose: 'Choose a subject', create: 'Create source', creating: 'Creating source…',
        created: 'Source created.', open: 'Open source', collectError: 'The source could not be created.',
        archive: 'Archive passages', archiveTitle: 'Document title', archiving: 'Archiving…',
        archived: 'Passages archived.', openArchive: 'Open document', opening: 'Opening…',
        archiveError: 'The passages could not be archived.', openError: 'The document could not be opened.' },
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

export function PassageBookmarks({ english, subjects }: { english: boolean; subjects: { id: string; name: string }[] }) {
  const labels = english ? copy.en : copy.es;
  const [attempt, setAttempt] = useState(0);
  const [bookmarks, setBookmarks] = useState<Bookmark[] | null>();
  const [removeError, setRemoveError] = useState(false);
  const [collecting, setCollecting] = useState<'source' | 'archive'>();
  const [selected, setSelected] = useState<string[]>([]);
  const [subject, setSubject] = useState('');
  const [title, setTitle] = useState('');
  const [creating, setCreating] = useState(false);
  const [collectError, setCollectError] = useState(false);
  const [sourceId, setSourceId] = useState<string>();
  const [archiveUri, setArchiveUri] = useState<string>();
  const [openingArchive, setOpeningArchive] = useState(false);
  const [archiveOpenError, setArchiveOpenError] = useState(false);
  const archiving = collecting === 'archive';
  const destination = subject || (subjects.length === 1 ? subjects[0].id : '');

  async function collectPassages(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCreating(true);
    setCollectError(false);
    try {
      const data = { title, bookmark_ids: selected };
      const result = await hoardJson<{ sourceId?: string; uri?: string }>(`${path}/${collecting}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(archiving ? data : { ...data, subject: destination }),
      });
      if (!result.sourceId && !result.uri) {
        setCollectError(true);
        return;
      }
      setSourceId(result.sourceId);
      setArchiveUri(result.uri);
      setArchiveOpenError(false);
      setCollecting(undefined);
      setSelected([]);
    } catch {
      setCollectError(true);
    } finally {
      setCreating(false);
    }
  }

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

  async function openArchive() {
    if (!archiveUri) return;
    setOpeningArchive(true);
    setArchiveOpenError(false);
    try {
      await openFamilyAddress(archiveUri);
    } catch {
      setArchiveOpenError(true);
    } finally {
      setOpeningArchive(false);
    }
  }

  async function remove(id: string) {
    setRemoveError(false);
    try {
      await hoardJson(`${path}/${encodeURIComponent(id)}`, { method: 'DELETE' });
      setBookmarks((previous) => previous?.filter((item) => item.id !== id));
      setSelected((previous) => previous.filter((value) => value !== id));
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
      {sourceId && (
        <p role="status" className="pb-2">
          {labels.created}{' '}
          <Link to={`/open/source/${encodeURIComponent(sourceId)}`} className="text-amber-400 underline">{labels.open}</Link>
        </p>
      )}
      {archiveUri && (
        <div className="flex flex-wrap items-center gap-x-3 pb-2">
          <p role="status">{labels.archived}</p>
          <button type="button" disabled={openingArchive} onClick={() => void openArchive()}
            className="py-2 text-amber-400 underline disabled:opacity-70">
            {openingArchive ? labels.opening : labels.openArchive}
          </button>
          {archiveOpenError && <p role="alert" className="w-full">{labels.openError}</p>}
        </div>
      )}
      {!!bookmarks?.length && (
        <>
        {collecting ? (
          <form onSubmit={collectPassages} className="mb-2 flex flex-wrap items-end gap-2">
            <label className="w-full sm:w-auto">
              {archiving ? labels.archiveTitle : labels.title}
              <input required value={title} onChange={(event) => setTitle(event.target.value)}
                className="mt-1 block w-full min-w-0 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-ink-100" />
            </label>
            {!archiving && <label className="w-full sm:w-auto">
              {labels.destination}
              <select value={destination} onChange={(event) => setSubject(event.target.value)}
                className="mt-1 block w-full max-w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-ink-100">
                <option value="">{labels.choose}</option>
                {subjects.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
              </select>
            </label>}
            <button type="submit" disabled={!selected.length || (!archiving && !destination) || creating}
              className="rounded-lg bg-amber-400 px-3 py-2 font-medium text-ink-950 disabled:opacity-70">
              {archiving ? (creating ? labels.archiving : labels.archive) : (creating ? labels.creating : labels.create)}
              {selected.length ? ` (${selected.length})` : ''}
            </button>
            <button type="button" disabled={creating} className="px-2 py-2 hover:text-ink-100 disabled:opacity-70"
              onClick={() => { setCollecting(undefined); setCollectError(false); }}>{labels.cancel}</button>
            {collectError && <p role="alert" className="w-full">{archiving ? labels.archiveError : labels.collectError}</p>}
          </form>
        ) : (
          <div className="mb-1 flex flex-wrap gap-1">
            <button type="button" onClick={() => setCollecting('source')}
              className="rounded-lg px-2 py-2 text-amber-400 hover:bg-ink-700">{labels.collect}</button>
            <button type="button" onClick={() => setCollecting('archive')}
              className="rounded-lg px-2 py-2 text-amber-400 hover:bg-ink-700">{labels.archive}</button>
          </div>
        )}
        <ul className="divide-y divide-ink-700">
          {bookmarks.map((item) => (
            <li key={item.id} className="py-2">
              {collecting && (
                <label className="mb-1 flex min-w-0 items-center gap-2">
                  <input type="checkbox" checked={selected.includes(item.id)} disabled={creating}
                    onChange={(event) => setSelected((previous) => event.target.checked
                      ? [...previous, item.id] : previous.filter((id) => id !== item.id))}
                    className="accent-amber-500" />
                  <span className="break-words">{item.title}</span>
                </label>
              )}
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
        </>
      )}
    </div>
  );
}
