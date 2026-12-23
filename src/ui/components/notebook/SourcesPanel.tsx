/**
 * SourcesPanel.tsx
 *
 * "Fuentes" tab: the notebook's indexed sources for this subject, upload from
 * the device, sync of the subject's PDFs stored in this browser (only the ones
 * the server lacks, by filename + size) and rescan of the repo resources.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Badge, EmptyState } from '@/ui/components';
import { listSources, uploadSource, rescanSources, deleteSource, reindexSource, locateItem, type LocatedPassage, type NotebookSource } from '@/data/hoardClient';
import { uploadMissingPdfs, type PdfUploadProgress } from '@/data/hoardSync';
import { useNotebook } from './NotebookContext';
import { FamilyRelated } from './FamilyRelated';
import { CopyFamilyAddress, familyAddress, familyCopy, useFamilyArrival, hoardThing } from '@/ui/components/FamilyAddress';

const ORIGIN_LABEL: Record<string, string> = {
  repo: 'Repositorio',
  resources: 'Repositorio',
  upload: 'Subido',
  path: 'Carpeta local',
  local: 'Carpeta local',
  studio: 'Estudio',
};

const ACCEPT = '.pdf,.md,.markdown,.txt,.docx';
const MAX_BYTES = 50 * 1024 * 1024;

/** Subjects whose stored PDFs were already offered to the server this session. */
const autoSynced = new Set<string>();

function formatBytes(n?: number): string {
  if (!n) return '';
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function StatusBadge({ s }: { s: NotebookSource }) {
  if (s.status === 'indexed') return <Badge color="sage">Indexada</Badge>;
  if (s.status === 'error') return <Badge color="rose">Error</Badge>;
  return <Badge color="amber">Indexando…</Badge>;
}

interface SourcesPanelProps {
  /** Called when the source list changes (for other tabs' counters). */
  onSources?: (sources: NotebookSource[]) => void;
  /** Opened from an address (Open by URI): the source to select and, with a chunk id, the passage to show. */
  focusSource?: string | null;
  focusChunk?: string | null;
  initialPassage?: LocatedPassage;
}

export function SourcesPanel({ onSources, focusSource, focusChunk, initialPassage }: SourcesPanelProps) {
  const { subjectId, serverSubjectId, findLocalPdf, openPdf } = useNotebook();
  const [sources, setSources] = useState<NotebookSource[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [pdfProgress, setPdfProgress] = useState<PdfUploadProgress | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  // The source whose «Relacionado en la familia» panel is open (one at a time).
  const [selected, setSelected] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  // Open by URI: the passage of the focused source (shown under it) and whether the focus was applied.
  const [passage, setPassage] = useState<{ sourceId: string; data: LocatedPassage } | null>(null);
  const focusApplied = useRef(false);
  const [awaitingPassage, setAwaitingPassage] = useState(Boolean(focusChunk && !initialPassage));
  const [target, setTarget] = useState<HTMLElement | null>(null);
  const focusItem = selected === focusSource ? sources?.find((source) => source.id === selected) : null;
  const announcement = useFamilyArrival(awaitingPassage ? null : target, focusItem?.title || focusItem?.filename || '');
  const sourceExists = sources?.some((source) => source.id === focusSource);

  const refresh = useCallback(async () => {
    try {
      const list = await listSources(serverSubjectId);
      setSources(list);
      onSources?.(list);
      setError(null);
      return list;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return null;
    }
  }, [serverSubjectId, onSources]);

  const syncStoredPdfs = useCallback(async (silent = false) => {
    setBusy('pdfs');
    setInfo(null);
    try {
      const uploaded = await uploadMissingPdfs(subjectId, setPdfProgress);
      if (uploaded.length > 0) setInfo(`${uploaded.length} PDF${uploaded.length === 1 ? '' : 's'} de este dispositivo añadido${uploaded.length === 1 ? '' : 's'} al cuaderno.`);
      else if (!silent) setInfo('Todos los PDFs guardados en este dispositivo ya están en el cuaderno.');
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
      setPdfProgress(null);
    }
  }, [subjectId, refresh]);

  // First load + one automatic pass of the subject's stored PDFs per session
  useEffect(() => {
    void (async () => {
      const list = await refresh();
      if (list && !autoSynced.has(subjectId)) {
        autoSynced.add(subjectId);
        void syncStoredPdfs(true);
      }
    })();
  }, [refresh, syncStoredPdfs, subjectId]);

  // Locations resolved by OpenItem already include the passage. Direct visits to the notebook can still fetch it.
  useEffect(() => {
    if (!focusSource || focusApplied.current || sourceExists === undefined) return;
    if (!sourceExists) {
      setInfo(familyCopy().missing);
      return;
    }
    setSelected(focusSource);
    const chunk = focusChunk && /^\d+$/.test(focusChunk) ? Number(focusChunk) : undefined;
    if (!chunk || initialPassage?.chunk === chunk) {
      focusApplied.current = true;
      if (initialPassage?.chunk === chunk && initialPassage) setPassage({ sourceId: focusSource, data: initialPassage });
      return;
    }
    const controller = new AbortController();
    locateItem('source', focusSource, chunk, controller.signal)
      .then((found) => {
        if (controller.signal.aborted) return;
        if (found.passage) setPassage({ sourceId: focusSource, data: found.passage });
        else setInfo(familyCopy().missingPassage);
      })
      .catch(() => { if (!controller.signal.aborted) setInfo(familyCopy().failed); })
      .finally(() => {
        if (!controller.signal.aborted) {
          focusApplied.current = true;
          setAwaitingPassage(false);
        }
      });
    return () => controller.abort();
  }, [focusSource, focusChunk, initialPassage, sourceExists]);

  // Poll while something is still being indexed
  const pending = sources?.some((s) => s.status !== 'indexed' && s.status !== 'error') ?? false;
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => { void refresh(); }, 3000);
    return () => clearInterval(t);
  }, [pending, refresh]);

  const onFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setBusy('upload');
    setError(null);
    setInfo(null);
    try {
      let n = 0;
      for (const f of Array.from(files)) {
        if (f.size > MAX_BYTES) {
          setError(`${f.name}: supera 50 MB.`);
          continue;
        }
        setInfo(`Subiendo ${f.name}…`);
        await uploadSource(serverSubjectId, f.name, f);
        n++;
      }
      setInfo(n > 0 ? `${n} archivo${n === 1 ? '' : 's'} subido${n === 1 ? '' : 's'}. Se indexará${n === 1 ? '' : 'n'} en segundo plano.` : null);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const onRescan = async () => {
    setBusy('rescan');
    setError(null);
    try {
      await rescanSources(serverSubjectId);
      setInfo('Reescaneo iniciado.');
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const onDelete = async (s: NotebookSource) => {
    const msg = s.origin === 'upload'
      ? `¿Quitar "${s.title || s.filename}" del cuaderno? Se borrará la copia subida.`
      : `¿Quitar "${s.title || s.filename}" del cuaderno? El archivo original no se toca.`;
    if (!confirm(msg)) return;
    try {
      await deleteSource(s.id);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const onRetry = async (s: NotebookSource) => {
    try {
      await reindexSource(s.id);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const indexed = sources?.filter((s) => s.status === 'indexed').length ?? 0;

  return (
    <div className="flex flex-col gap-4">
      {/* Actions */}
      <div className="flex flex-wrap items-center gap-2">
        <input
          ref={fileRef}
          type="file"
          accept={ACCEPT}
          multiple
          className="hidden"
          onChange={(e) => void onFiles(e.target.files)}
        />
        <Button size="sm" onClick={() => fileRef.current?.click()} loading={busy === 'upload'} disabled={!!busy}>
          Subir archivos
        </Button>
        <Button size="sm" variant="secondary" onClick={() => void syncStoredPdfs()} loading={busy === 'pdfs'} disabled={!!busy}
          title="Sube los PDFs de esta asignatura guardados en el navegador que el cuaderno aún no tiene">
          Sincronizar PDFs guardados
        </Button>
        <Button size="sm" variant="ghost" onClick={() => void onRescan()} loading={busy === 'rescan'} disabled={!!busy}
          title="Vuelve a buscar PDFs y apuntes en resources/ de la asignatura">
          Reescanear
        </Button>
        {sources && (
          <span className="text-xs text-ink-500 ml-auto">
            {indexed}/{sources.length} indexadas
          </span>
        )}
      </div>

      <p className="text-xs text-ink-500 -mt-2">PDF, Markdown, TXT o DOCX (máx. 50 MB). Se guardan solo en tu PC.</p>

      {pdfProgress && pdfProgress.total > 0 && (
        <p className="text-xs text-amber-400">
          Subiendo PDFs guardados: {pdfProgress.done}/{pdfProgress.total}
          {pdfProgress.current ? ` · ${pdfProgress.current}` : ''}
        </p>
      )}
      {info && <p className="text-xs text-sage-400">{info}</p>}
      {error && <p className="text-sm text-rose-400">{error}</p>}

      {/* List */}
      <span className="sr-only" role="status">{announcement}</span>
      {sources === null && !error && <p className="text-sm text-ink-500">Cargando fuentes…</p>}

      {sources && sources.length === 0 && (
        <EmptyState
          title="Sin fuentes todavía"
          description="Sube tus apuntes o PDFs, o pon los archivos en resources/ de la asignatura y pulsa Reescanear."
        />
      )}

      {sources && sources.length > 0 && (
        <ul className="min-w-0 flex flex-col divide-y divide-ink-800 border border-ink-700 rounded-xl bg-ink-800/50">
          {sources.map((s) => (
            <li key={s.id} id={`source-${s.id}`} tabIndex={-1} {...hoardThing('document', s.id, s.title || s.filename)}
              ref={focusSource === s.id && selected === s.id && passage?.sourceId !== s.id ? setTarget : undefined} data-selected={selected === s.id ? 'true' : undefined}
              className={`px-4 py-3 ${selected === s.id ? 'bg-ink-800/80' : ''}`}>
              <div className="flex items-start gap-3">
                <div className="w-9 h-9 flex-shrink-0 rounded-lg bg-ink-900 border border-ink-700 flex items-center justify-center text-[10px] font-mono uppercase text-ink-400">
                  {(s.kind || s.filename.split('.').pop() || '').slice(0, 4)}
                </div>
                <div className="min-w-0 flex-1">
                  {/* The title opens and closes «Relacionado en la familia» for this source */}
                  <button
                    type="button"
                    className="block max-w-full text-left text-sm text-ink-100 truncate rounded hover:text-amber-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-400"
                    title={`${s.filename} · ver lo relacionado en la familia`}
                    aria-expanded={selected === s.id}
                    aria-controls={selected === s.id ? `source-detail-${s.id}` : undefined}
                    onClick={() => setSelected((current) => (current === s.id ? null : s.id))}
                  >
                    {s.title || s.filename}
                  </button>
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mt-1 text-xs text-ink-500">
                    <StatusBadge s={s} />
                    <span>{ORIGIN_LABEL[s.origin] ?? s.origin}</span>
                    {s.pages ? <span>· {s.pages} pág.</span> : null}
                    {s.chunks ? <span>· {s.chunks} fragmentos</span> : null}
                    {s.bytes ? <span>· {formatBytes(s.bytes)}</span> : null}
                    {findLocalPdf(s.filename) && <span className="text-sage-400">· PDF en este dispositivo</span>}
                  </div>
                  {s.status === 'error' && s.error && <p className="text-xs text-rose-400 mt-1 break-words">{s.error}</p>}
                  {s.status === 'error' && (
                    <button type="button" onClick={() => void onRetry(s)}
                      className="mt-1 text-xs text-amber-300 underline hover:text-amber-200">
                      Reintentar
                    </button>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => void onDelete(s)}
                  className="text-ink-500 hover:text-rose-400 transition-colors p-1 rounded-lg hover:bg-ink-700 flex-shrink-0"
                  title="Quitar del cuaderno"
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              {selected === s.id && passage?.sourceId === s.id && (
                <figure id={`passage-${s.id}`} tabIndex={-1}
                  ref={focusSource === s.id ? setTarget : undefined} className="mt-3 sm:ml-12 rounded-lg border border-amber-500/50 bg-amber-500/10 px-3 py-2">
                  <figcaption className="flex flex-wrap items-center gap-x-2 text-[11px] text-amber-300 mb-1">
                    <span>Pasaje{passage.data.page ? ` · pág. ${passage.data.page}` : ''}{passage.data.heading ? ` · ${passage.data.heading}` : ''}</span>
                    {passage.data.page && findLocalPdf(s.filename) ? (
                      <button type="button" className="underline hover:text-amber-200"
                        onClick={() => openPdf(findLocalPdf(s.filename) as string, passage.data.page ?? 1)}>
                        Ver la página
                      </button>
                    ) : null}
                  </figcaption>
                  <blockquote className="text-sm text-ink-100 whitespace-pre-wrap break-words max-h-64 overflow-y-auto" tabIndex={0}>
                    <mark className="bg-transparent text-inherit">{passage.data.text}</mark>
                  </blockquote>
                </figure>
              )}
              {selected === s.id && (
                <section id={`source-detail-${s.id}`} className="mt-3 grid gap-3 min-w-0">
                  <div className="flex flex-wrap gap-3">
                    {passage?.sourceId === s.id ? (
                      <CopyFamilyAddress uri={`${familyAddress('document', s.id)}#ord:${passage.data.ord}/chunk:${passage.data.chunk}${passage.data.page ? `/page:${passage.data.page}` : ''}`} />
                    ) : <CopyFamilyAddress uri={familyAddress('document', s.id)} />}
                  </div>
                  <FamilyRelated sourceId={s.id} title={s.title || s.filename.replace(/\.[^.]+$/, '')}
                    isPrivate={s.status !== 'indexed'} />
                </section>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
