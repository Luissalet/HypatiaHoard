import { useEffect, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { openFamilyAddress } from '@/data/familyOpen';
import { downloadMarkdown } from '@/data/exportStudyGuide';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';
import { EvidenceFreshness, type FreshnessState } from './EvidenceFreshness';
import { EvidenceHistory } from './EvidenceHistory';
import { EvidenceRelated } from './EvidenceRelated';
import { EvidenceProof, type ProofState } from './EvidenceProof';
import { EvidenceReview } from './EvidenceReview';
import { EvidenceHandoff, type EvidenceReceipt } from './EvidenceHandoff';

export interface EvidenceRef {
  uri: string;
  locator?: string | null;
  revision: string;
}

interface Summary {
  id: string;
  title: string;
  subjectName: string;
}

interface Passage {
  source: EvidenceRef;
  excerpt: string;
  note?: string;
  title?: string;
  sourceId?: string;
  chunkId?: number;
  reusedFrom?: { reportId: string; position: number; ref: EvidenceRef };
}

export interface EvidenceReport extends Summary {
  subjectId: string;
  claim: string;
  questions: string[];
  passages: Passage[];
  sourceId: string;
  context: { origin: EvidenceRef; project?: EvidenceRef } | null;
  incoming?: { origin: EvidenceRef };
  sent?: EvidenceReceipt[];
  reviewCards?: Record<string, string>;
  reportRef: EvidenceRef;
  passageRefs?: EvidenceRef[];
  publication?: Publication;
  archive?: ArchiveReceipt;
  previous?: EvidenceRef & { id: string };
  proof?: ProofState;
  check?: FreshnessState;
}

interface Publication extends EvidenceRef {
  status: 'published' | 'pending' | 'unavailable';
}

interface ArchiveReceipt {
  status: 'archived';
  uri: string;
  reportRef: EvidenceRef;
}

interface Bookmark {
  id: string;
  chunkId: number | null;
  title: string;
  snippet: string;
  note: string;
}

type Subject = { id: string; name: string };
type CitationSelection = { report_id: string; positions: number[] };
const endpoint = '/notebook/library/evidence';

const copy = {
  es: {
    revise: 'Preparar revisión', saveRevision: 'Guardar revisión', previous: 'Ver revisión anterior',
    morePassages: 'Añadir pasajes guardados', currentPassages: 'Pasajes de esta revisión',
    reuse: 'Añadir citas de otros informes', reportSearch: 'Buscar informe de origen',
    sourceReport: 'Informe de origen', chooseReport: 'Elige un informe',
    noOtherReports: 'Todavía no hay otros informes con citas.', originalCitation: 'Ver cita de origen',
    editFocusedNote: 'Editar esta nota', editNote: 'Editar nota', noteForCitation: 'Nota de la cita',
    keepPassage: 'Conservar cita', moveUp: 'Subir cita', moveDown: 'Bajar cita',
    create: 'Nuevo informe', cancel: 'Cancelar', back: 'Volver a evidencias', save: 'Guardar informe',
    subject: 'Asignatura', subjectEmpty: 'Elige una asignatura', title: 'Título', claim: 'Afirmación',
    searchReports: 'Buscar informes', searchHint: 'Título o asignatura', allSubjects: 'Todas las asignaturas',
    latest: 'Solo revisiones vigentes', emptySearch: 'Ningún informe coincide con la búsqueda y los filtros.',
    questions: 'Preguntas pendientes', questionHint: 'Una pregunta por línea', passages: 'Pasajes guardados',
    emptyPassages: 'Guarda un pasaje para citarlo en el informe.', empty: 'Aún no hay informes de evidencias.',
    loading: 'Cargando evidencias…', failed: 'No se han podido cargar las evidencias.',
    saveError: 'No se ha podido guardar el informe.', retry: 'Reintentar', open: 'Ver pasaje',
    openError: 'No se ha podido abrir el pasaje.', source: 'Abrir como fuente', revision: 'Revisión',
    sendCitation: 'Enviar esta cita', openHandoff: 'Ir al envío', searchCitations: 'Buscar citas', citationHint: 'Página, fragmento, título o nota',
    citationNav: 'Navegar por las citas', previousCitation: 'Cita anterior', nextCitation: 'Cita siguiente',
    citationOf: 'de', citation: 'Cita', noCitationsFound: 'Ninguna cita coincide con la búsqueda.',
    citations: 'Pasajes citados', received: 'Recibido de', openOrigin: 'Abrir origen',
    openOriginError: 'No se ha podido abrir el origen de la entrega. Vuelve a intentarlo.', copyAddress: 'Copiar dirección', copyPassage: 'Copiar dirección del pasaje',
    copied: 'Dirección copiada.', copyError: 'Selecciona la dirección para copiarla.',
    exportCitation: 'Descargar cita', exportMarkdown: 'Descargar Markdown', exportFailed: 'No se ha podido descargar el informe. Vuelve a intentarlo.',
    archive: 'Archivar informe', archived: 'Informe archivado.', openArchive: 'Abrir documento archivado',
    archiveError: 'No se ha podido archivar el informe.', openArchiveError: 'No se ha podido abrir el documento archivado.',
    publish: 'Publicar en memoria central', published: 'Publicado en memoria central.',
    pending: 'Publicación pendiente.', unavailable: 'La memoria central no ha confirmado la publicación.',
  },
  en: {
    revise: 'Prepare revision', saveRevision: 'Save revision', previous: 'Open previous revision',
    morePassages: 'Add saved passages', currentPassages: 'Passages in this revision',
    reuse: 'Add citations from other reports', reportSearch: 'Find a source report',
    sourceReport: 'Source report', chooseReport: 'Choose a report',
    noOtherReports: 'There are no other reports with citations yet.', originalCitation: 'Open citation in source report',
    editFocusedNote: 'Edit this note', editNote: 'Edit note', noteForCitation: 'Note for citation',
    keepPassage: 'Keep citation', moveUp: 'Move citation up', moveDown: 'Move citation down',
    create: 'New report', cancel: 'Cancel', back: 'Back to evidence', save: 'Save report',
    subject: 'Subject', subjectEmpty: 'Choose a subject', title: 'Title', claim: 'Claim',
    searchReports: 'Find reports', searchHint: 'Title or subject', allSubjects: 'All subjects',
    latest: 'Latest revisions only', emptySearch: 'No reports match the search and filters.',
    questions: 'Open questions', questionHint: 'One question per line', passages: 'Saved passages',
    emptyPassages: 'Save a passage to cite it here.', empty: 'No evidence reports yet.',
    loading: 'Loading evidence…', failed: 'Evidence could not be loaded.',
    saveError: 'The report could not be saved.', retry: 'Try again', open: 'Open passage',
    openError: 'The passage could not be opened.', source: 'Open as a source', revision: 'Revision',
    sendCitation: 'Send this citation', openHandoff: 'Go to delivery', searchCitations: 'Find citations', citationHint: 'Page, excerpt, title or note',
    citationNav: 'Navigate citations', previousCitation: 'Previous citation', nextCitation: 'Next citation',
    citationOf: 'of', citation: 'Citation', noCitationsFound: 'No citations match the search.',
    citations: 'Cited passages', received: 'Received from', openOrigin: 'Open delivery origin',
    openOriginError: 'The delivery origin could not be opened. Try again.', copyAddress: 'Copy address', copyPassage: 'Copy passage address',
    copied: 'Address copied.', copyError: 'Select the address to copy it.',
    exportCitation: 'Download citation', exportMarkdown: 'Download Markdown', exportFailed: 'The report could not be downloaded. Try again.',
    archive: 'Archive report', archived: 'Report archived.', openArchive: 'Open archived document',
    archiveError: 'The report could not be archived.', openArchiveError: 'The archived document could not be opened.',
    publish: 'Publish to central memory', published: 'Published to central memory.',
    pending: 'Publication pending.', unavailable: 'Central memory has not confirmed publication.',
  },
};

const field = 'mt-1 block w-full min-w-0 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ink-100';

function ReportCitationPicker({ exclude, selections, onChange, labels }: {
  exclude?: string; selections: CitationSelection[]; onChange: (selections: CitationSelection[]) => void; labels: typeof copy.es;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [options, setOptions] = useState<Summary[] | null>();
  const [sourceId, setSourceId] = useState('');
  const [source, setSource] = useState<{ id: string; report: EvidenceReport | null }>();
  const reports = options?.filter((item) => item.id !== exclude) ?? [];
  const matches = reports.filter((report) =>
    citationSearchText(`${report.title} ${report.subjectName}`).includes(citationSearchText(query.trim())));
  const candidate = source?.id === sourceId ? source.report : undefined;
  const count = selections.reduce((total, item) => total + item.positions.length, 0);
  const chosen = selections.find((item) => item.report_id === sourceId)?.positions ?? [];

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    void hoardJson<{ reports: Summary[] }>(endpoint, { signal: controller.signal }).then(({ reports }) => {
      if (!controller.signal.aborted) setOptions(reports);
    }).catch(() => {
      if (!controller.signal.aborted) setOptions(null);
    });
    return () => controller.abort();
  }, [open, attempt]);

  useEffect(() => {
    if (!open || !sourceId) return;
    const controller = new AbortController();
    void hoardJson<EvidenceReport>(`${endpoint}/${encodeURIComponent(sourceId)}`, { signal: controller.signal }).then((report) => {
      if (!controller.signal.aborted) setSource({ id: sourceId, report });
    }).catch(() => {
      if (!controller.signal.aborted) setSource({ id: sourceId, report: null });
    });
    return () => controller.abort();
  }, [open, sourceId, attempt]);

  function toggle(position: number, keep: boolean) {
    const positions = keep ? [...chosen, position].sort((a, b) => a - b) : chosen.filter((value) => value !== position);
    if (!positions.length) onChange(selections.filter((item) => item.report_id !== sourceId));
    else if (!chosen.length) onChange([...selections, { report_id: sourceId, positions }]);
    else onChange(selections.map((item) => item.report_id === sourceId ? { ...item, positions } : item));
  }

  return <details className="rounded-lg border border-ink-700" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer rounded-lg px-3 py-2 font-medium text-ink-100">
      {labels.reuse}{count > 0 && ` · ${count}`}
    </summary>
    <div className="space-y-2 px-3 pb-3">
      {(options === undefined || (!!sourceId && candidate === undefined)) && <p role="status">{labels.loading}</p>}
      {(options === null || candidate === null) && <div className="flex flex-wrap items-center gap-2">
        <p role="alert">{labels.failed}</p>
        <Button type="button" size="sm" variant="ghost" onClick={() => {
          if (options === null) setOptions(undefined);
          if (candidate === null) setSource(undefined);
          setAttempt((value) => value + 1);
        }}>{labels.retry}</Button>
      </div>}
      {options && !reports.length && <p>{labels.noOtherReports}</p>}
      {!!reports.length && <>
        <label className="block">
          {labels.reportSearch}
          <input type="search" className={field} value={query} onChange={(event) => {
            setQuery(event.target.value);
            setSourceId('');
          }} />
        </label>
        {matches.length ? <label className="block">
          {labels.sourceReport}
          <select aria-label={labels.sourceReport} className={field} value={sourceId}
            onChange={(event) => setSourceId(event.target.value)}>
            <option value="">{labels.chooseReport}</option>
            {matches.map((item) => <option key={item.id} value={item.id}>{item.title} · {item.subjectName}</option>)}
          </select>
        </label> : <p role="status">{labels.emptySearch}</p>}
      </>}
      {candidate && <ol className="max-h-60 divide-y divide-ink-700 overflow-y-auto">
        {candidate.passages.map((passage, index) => {
          const position = index + 1;
          const name = [`${labels.citation} ${position}`, passage.source.locator, passage.title].filter(Boolean).join(' · ');
          return <li key={position}>
            <label className="flex min-w-0 items-start gap-2 py-2">
              <input type="checkbox" className="mt-1 shrink-0 accent-amber-500" aria-label={name}
                checked={chosen.includes(position)} onChange={(event) => toggle(position, event.target.checked)} />
              <span className="min-w-0 break-words">
                <span className="block font-medium text-ink-100">{name}</span>
                <span className="line-clamp-2 text-xs">{passage.note || passage.excerpt}</span>
              </span>
            </label>
          </li>;
        })}
      </ol>}
    </div>
  </details>;
}

function ReportForm({ labels, subjects, previous, initialNotePosition, onSave, onCancel }: {
  labels: typeof copy.es; subjects: Subject[]; previous?: EvidenceReport; initialNotePosition?: number;
  onSave: (report: EvidenceReport, position?: number) => void; onCancel: () => void;
}) {
  const [bookmarks, setBookmarks] = useState<Bookmark[] | null>();
  const [attempt, setAttempt] = useState(0);
  const [subject, setSubject] = useState(subjects.length === 1 ? subjects[0].id : '');
  const [title, setTitle] = useState(previous?.title ?? '');
  const [claim, setClaim] = useState(previous?.claim ?? '');
  const [questions, setQuestions] = useState(previous?.questions.join('\n') ?? '');
  const [selected, setSelected] = useState<string[]>([]);
  const [citations, setCitations] = useState<CitationSelection[]>([]);
  const [cited, setCited] = useState(() => previous?.passages.map((passage, index) => ({
    passage, position: index + 1, keep: true,
  })) ?? []);
  const retained = cited.filter((item) => item.keep).map((item) => item.position);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void hoardJson<{ bookmarks: Bookmark[] }>('/notebook/library/bookmarks', { signal: controller.signal })
      .then(({ bookmarks }) => {
        if (!controller.signal.aborted) setBookmarks(bookmarks.filter((item) => item.chunkId !== null));
      }).catch(() => {
        if (!controller.signal.aborted) setBookmarks(null);
      });
    return () => controller.abort();
  }, [attempt]);

  function move(index: number, offset: number) {
    setCited((items) => {
      const next = [...items];
      [next[index], next[index + offset]] = [next[index + offset], next[index]];
      return next;
    });
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFailed(false);
    try {
      const url = previous ? `${endpoint}/${encodeURIComponent(previous.id)}/revisions` : endpoint;
      const fields = { title, claim, questions: questions.split('\n'), bookmark_ids: selected, citations };
      const saved = await hoardJson<EvidenceReport>(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(previous ? { ...fields, passage_order: retained, passage_notes: notes } : { ...fields, subject }),
      });
      const position = initialNotePosition === undefined ? 0 : retained.indexOf(initialNotePosition) + 1;
      onSave(saved, position || undefined);
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-3">
      {previous ? <p>{previous.subjectName}</p> : <label className="block text-sm">
        {labels.subject}
        <select value={subject} onChange={(event) => setSubject(event.target.value)} className={field}>
          <option value="">{labels.subjectEmpty}</option>
          {subjects.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>}
      <label className="block text-sm">{labels.title}
        <input value={title} onChange={(event) => setTitle(event.target.value)} className={field} />
      </label>
      <label className="block text-sm">{labels.claim}
        <textarea value={claim} onChange={(event) => setClaim(event.target.value)} className={field} rows={2} />
      </label>
      <label className="block text-sm">{labels.questions}
        <textarea value={questions} onChange={(event) => setQuestions(event.target.value)}
          className={field} placeholder={labels.questionHint} rows={2} />
      </label>
      {previous && (
        <fieldset>
          <legend className="text-sm font-medium text-ink-100">{labels.currentPassages}</legend>
          <ol className="divide-y divide-ink-700">
            {cited.map(({ passage, position, keep }, index) => (
              <li key={position} className="flex flex-wrap items-start gap-2 py-2">
                <label className="flex min-w-0 flex-1 items-start gap-2">
                  <input type="checkbox" checked={keep} aria-label={`${labels.keepPassage} ${position}`}
                    onChange={(event) => {
                      const checked = event.target.checked;
                      setCited((items) => items.map((item) => item.position === position ? { ...item, keep: checked } : item));
                    }} className="mt-1 shrink-0 accent-amber-500" />
                  <span className="min-w-0 break-words">
                    <span className="block font-medium text-ink-100">{passage.title || passage.source.uri}</span>
                    {passage.source.locator && <span className="block text-xs">{passage.source.locator}</span>}
                    <span className="line-clamp-2">{(notes[position] ?? passage.note) || passage.excerpt}</span>
                  </span>
                </label>
                <div className="flex shrink-0 items-center gap-1">
                  <Button type="button" size="sm" variant="ghost" aria-label={`${labels.moveUp} ${position}`}
                    disabled={index === 0} onClick={() => move(index, -1)}>↑</Button>
                  <Button type="button" size="sm" variant="ghost" aria-label={`${labels.moveDown} ${position}`}
                    disabled={index === cited.length - 1} onClick={() => move(index, 1)}>↓</Button>
                </div>
                {keep && <details className="w-full ps-5" open={initialNotePosition === position || undefined}>
                  <summary className="cursor-pointer rounded py-1 text-amber-400">{labels.editNote}</summary>
                  <textarea rows={2} className={field} aria-label={`${labels.noteForCitation} ${position}`}
                    value={notes[position] ?? passage.note ?? ''} autoFocus={initialNotePosition === position}
                    onChange={(event) => {
                      const value = event.target.value;
                      setNotes((previous) => ({ ...previous, [position]: value }));
                    }} />
                </details>}
              </li>
            ))}
          </ol>
        </fieldset>
      )}
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-ink-100">{previous ? labels.morePassages : labels.passages}</legend>
        {bookmarks === undefined && <p role="status">{labels.loading}</p>}
        {bookmarks === null && <div className="flex flex-wrap items-center gap-2">
          <p role="alert">{labels.failed}</p><Button type="button" size="sm" variant="ghost"
            onClick={() => { setBookmarks(undefined); setAttempt((n) => n + 1); }}>{labels.retry}</Button>
        </div>}
        {bookmarks?.length === 0 && <p>{labels.emptyPassages}</p>}
        <div className="max-h-60 divide-y divide-ink-700 overflow-y-auto">
          {bookmarks?.map((passage) => (
            <label key={passage.id} className="flex min-w-0 items-start gap-2 py-2">
              <input type="checkbox" checked={selected.includes(passage.id)} className="mt-1 shrink-0 accent-amber-500"
                onChange={(event) => setSelected((older) => event.target.checked
                  ? [...older, passage.id] : older.filter((id) => id !== passage.id))} />
              <span className="min-w-0 break-words">
                <span className="block font-medium text-ink-100">{passage.title}</span>
                {passage.note || passage.snippet}
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <ReportCitationPicker exclude={previous?.id} selections={citations} onChange={setCitations} labels={labels} />
      {failed && <p role="alert">{labels.saveError}</p>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" loading={saving} disabled={!title.trim() || (!previous && !subject) || !(retained.length || selected.length || citations.length)}>
          {previous ? labels.saveRevision : labels.save}</Button>
        <Button type="button" size="sm" variant="ghost" disabled={saving} onClick={onCancel}>{labels.cancel}</Button>
      </div>
    </form>
  );
}

function CitedPassage({ passage, labels, position, total, reportId, english, address, selected, onSelect, onSend, onEdit }: {
  passage: Passage; labels: typeof copy.es; position: number; total: number; reportId: string;
  english: boolean; address?: EvidenceRef; selected: boolean;
  onSelect: (id: string, position: number) => void; onSend: () => void; onEdit: () => void;
}) {
  const origin = passage.reusedFrom;
  const [opening, setOpening] = useState(false);
  const [failed, setFailed] = useState(false);

  async function openOriginal() {
    setOpening(true);
    setFailed(false);
    try {
      await openFamilyAddress(passage.source.uri, passage.source.locator);
    } catch {
      setFailed(true);
    } finally {
      setOpening(false);
    }
  }

  return (
    <li id={`evidence-passage-${position}`} tabIndex={selected ? -1 : undefined}
      data-selected-passage={selected || undefined}
      className={`space-y-1 break-words py-3 ${selected ? 'rounded border border-amber-500 px-2' : ''}`}>
      <p className="font-medium text-ink-100">{passage.title || passage.source.uri}</p>
      <blockquote className="whitespace-pre-wrap border-l-2 border-amber-500/60 pl-2">{passage.excerpt}</blockquote>
      {passage.note && <p className="whitespace-pre-wrap">{passage.note}</p>}
      <p className="text-xs">{[passage.source.locator, `${labels.revision} ${passage.source.revision}`].filter(Boolean).join(' · ')}</p>
      <div className="flex flex-wrap items-center gap-x-3">
        {passage.sourceId && passage.chunkId !== undefined ? (
          <Link to={`/open/source/${encodeURIComponent(passage.sourceId)}?chunk=${passage.chunkId}`}
            className="inline-block py-2 text-amber-400 underline">{labels.open}</Link>
        ) : (
          <Button size="sm" variant="ghost" loading={opening} onClick={() => void openOriginal()}>{labels.open}</Button>
        )}
        {address && <ReportAddress uri={address.uri} labels={labels} copyLabel={labels.copyPassage} />}
        {selected && <ExportEvidence reportId={reportId} position={position} english={english} labels={labels} />}
        {selected && <Button size="sm" variant="ghost" onClick={onSend}>{labels.sendCitation}</Button>}
        {selected && <Button size="sm" variant="ghost" onClick={onEdit}>{labels.editFocusedNote}</Button>}
        {origin && <Button size="sm" variant="ghost" onClick={() => onSelect(origin.reportId, origin.position)}>
          {labels.originalCitation}
        </Button>}
      </div>
      {failed && <p role="alert">{labels.openError}</p>}
      {selected && total > 1 && <nav aria-label={labels.citationNav} className="space-y-1 border-t border-ink-700 pt-2">
        <p className="text-xs">{labels.citation} {position} {labels.citationOf} {total}</p>
        <div className="flex flex-wrap gap-2">
          {position > 1 && <Button size="sm" variant="secondary" onClick={() => onSelect(reportId, position - 1)}>
            {labels.previousCitation}
          </Button>}
          {position < total && <Button size="sm" variant="secondary" onClick={() => onSelect(reportId, position + 1)}>
            {labels.nextCitation}
          </Button>}
        </div>
      </nav>}
    </li>
  );
}

function ReportAddress({ uri, labels, copyLabel = labels.copyAddress }: {
  uri: string; labels: typeof copy.es; copyLabel?: string;
}) {
  const [status, setStatus] = useState<'copied' | 'copyError'>();

  async function copyAddress() {
    try {
      await navigator.clipboard.writeText(uri);
      setStatus('copied');
    } catch {
      setStatus('copyError');
    }
  }

  return (
    <>
      <Button size="sm" variant="ghost" onClick={() => void copyAddress()}>{copyLabel}</Button>
      {status && <p role="status" className="w-full break-all">
        {labels[status]} {status === 'copyError' && <code>{uri}</code>}
      </p>}
    </>
  );
}

function PublishEvidence({ report, labels }: { report: EvidenceReport; labels: typeof copy.es }) {
  const [status, setStatus] = useState<Publication['status']>();
  const [saving, setSaving] = useState(false);
  const current = status ?? report.publication?.status;

  async function publish() {
    setSaving(true);
    try {
      const result = await hoardJson<Publication>(`${endpoint}/${encodeURIComponent(report.id)}/publish`, { method: 'POST' });
      setStatus(result.status);
    } catch {
      setStatus('unavailable');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-x-3">
      {current !== 'published' && (
        <Button size="sm" variant="secondary" loading={saving} onClick={() => void publish()}>
          {current ? labels.retry : labels.publish}
        </Button>
      )}
      {current && <p role={current === 'unavailable' ? 'alert' : 'status'}>{labels[current]}</p>}
    </div>
  );
}

function ArchiveEvidence({ report, labels }: { report: EvidenceReport; labels: typeof copy.es }) {
  const [created, setCreated] = useState<ArchiveReceipt>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<'archiveError' | 'openArchiveError'>();
  const receipt = created ?? report.archive;

  async function archive() {
    setLoading(true);
    setError(undefined);
    try {
      if (receipt) {
        await openFamilyAddress(receipt.uri);
      } else {
        const response = await hoardJson<ArchiveReceipt | { status: 'unavailable' }>(
          `${endpoint}/${encodeURIComponent(report.id)}/archive`, { method: 'POST' },
        );
        if (response.status === 'archived') setCreated(response);
        else setError('archiveError');
      }
    } catch {
      setError(receipt ? 'openArchiveError' : 'archiveError');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-x-3">
      <Button size="sm" variant="secondary" loading={loading} onClick={() => void archive()}>
        {receipt ? labels.openArchive : labels.archive}
      </Button>
      {receipt && <p role="status">{labels.archived}</p>}
      {error && <p className="w-full" role="alert">{labels[error]}</p>}
    </div>
  );
}

function EvidenceOrigin({ origin, labels }: { origin: EvidenceRef; labels: typeof copy.es }) {
  const [opening, setOpening] = useState(false);
  const [failed, setFailed] = useState(false);

  async function open() {
    setOpening(true);
    setFailed(false);
    try {
      await openFamilyAddress(origin.uri, origin.locator);
    } catch {
      setFailed(true);
    } finally {
      setOpening(false);
    }
  }

  return <div>
    <p className="text-xs break-all">{labels.received} {origin.uri}</p>
    <div className="flex flex-wrap items-center gap-x-2">
      <Button size="sm" variant="ghost" loading={opening} onClick={() => void open()}>{labels.openOrigin}</Button>
      <p className="min-w-0 break-words text-xs">
        {[origin.locator, `${labels.revision} ${origin.revision}`].filter(Boolean).join(' · ')}
      </p>
    </div>
    {failed && <p role="alert">{labels.openOriginError}</p>}
  </div>;
}

function ExportEvidence({ reportId, position, english, labels }: {
  reportId: string; position?: number; english: boolean; labels: typeof copy.es;
}) {
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);

  async function download() {
    setLoading(true);
    setFailed(false);
    try {
      const params = new URLSearchParams({ language: english ? 'en' : 'es' });
      if (position !== undefined) params.set('position', String(position));
      const url = `${endpoint}/${encodeURIComponent(reportId)}/markdown?${params}`;
      const { markdown, filename } = await hoardJson<{ markdown: string; filename: string }>(url);
      downloadMarkdown(markdown, filename);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  return <div>
    <Button size="sm" variant="ghost" loading={loading} onClick={() => void download()}>
      {position === undefined ? labels.exportMarkdown : labels.exportCitation}
    </Button>
    {failed && <p role="alert">{labels.exportFailed}</p>}
  </div>;
}

function citationSearchText(value: string) {
  return value.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}

function CitationSearch({ passages, labels, onSelect }: {
  passages: Passage[]; labels: typeof copy.es; onSelect: (position: number) => void;
}) {
  const [query, setQuery] = useState('');
  const words = citationSearchText(query).trim().split(/\s+/).filter(Boolean);
  const matches = words.length ? passages.flatMap((passage, index) => {
    const position = index + 1;
    const searchable = citationSearchText([position, passage.title, passage.source.locator, passage.excerpt, passage.note].join(' '));
    return words.every((word) => searchable.includes(word)) ? [{ passage, position }] : [];
  }) : [];

  return <details className="rounded-lg border border-ink-700">
    <summary className="cursor-pointer rounded-lg px-3 py-2 font-medium text-ink-100">{labels.searchCitations}</summary>
    <div className="px-3 pb-3">
      <input type="search" className={field} aria-label={labels.searchCitations} placeholder={labels.citationHint}
        value={query} onChange={(event) => setQuery(event.target.value)} />
      {!!words.length && !matches.length && <p role="status" className="pt-2">{labels.noCitationsFound}</p>}
      {!!matches.length && <ol className="divide-y divide-ink-700 pt-1">
        {matches.map(({ passage, position }) => (
          <li key={position}>
            <button type="button" className="block w-full break-words rounded py-2 text-left hover:bg-ink-700"
              onClick={() => onSelect(position)}>
              <span className="block font-medium text-amber-400 underline">
                {[`${labels.citation} ${position}`, passage.source.locator, passage.title].filter(Boolean).join(' · ')}
              </span>
              <span className="line-clamp-2 text-xs">{passage.excerpt}</span>
            </button>
          </li>
        ))}
      </ol>}
    </div>
  </details>;
}

function openEvidenceHandoff() {
  const panel = document.querySelector<HTMLDetailsElement>('#evidence-handoff');
  if (!panel) return;
  panel.open = true;
  panel.querySelector('summary')?.focus({ preventScroll: true });
  panel.scrollIntoView({ block: 'start' });
}

function focusPassage(position: string | number) {
  const passage = document.getElementById(`evidence-passage-${position}`);
  passage?.focus({ preventScroll: true });
  passage?.scrollIntoView({ block: 'center' });
}

export function EvidenceNotebook({ english, subjects }: { english: boolean; subjects: Subject[] }) {
  const labels = english ? copy.en : copy.es;
  const [params, setParams] = useSearchParams();
  const reportId = params.get('report');
  const selectedPassage = params.get('passage');
  const query = params.get('evidence_q') ?? '';
  const subject = params.get('evidence_subject') ?? '';
  const latest = params.get('evidence_latest') === '1';
  const filters = new URLSearchParams();
  if (query.trim()) filters.set('q', query.trim());
  if (subject) filters.set('subject', subject);
  if (latest) filters.set('latest_only', 'true');
  const listSearch = filters.toString();
  const [creating, setCreating] = useState(false);
  const [revisionBase, setRevisionBase] = useState<EvidenceReport>();
  const [revisionNotePosition, setRevisionNotePosition] = useState<number>();
  const [handoffSelection, setHandoffSelection] = useState<{ reportId: string; position: number }>();
  const [showHistory, setShowHistory] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [data, setData] = useState<{ route: string; reports?: Summary[]; report?: EvidenceReport; failed?: boolean }>();
  const route = reportId ?? `list:${listSearch}`;

  function updateFilter(key: 'evidence_q' | 'evidence_subject' | 'evidence_latest', value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  }

  function prepareRevision(base: EvidenceReport, position?: number) {
    setRevisionBase(base);
    setRevisionNotePosition(position);
    setCreating(true);
  }

  function select(id?: string, passage?: number) {
    if (!creating && id === reportId && passage !== undefined && String(passage) === selectedPassage) {
      focusPassage(passage);
      return;
    }
    setCreating(false);
    setRevisionBase(undefined);
    setRevisionNotePosition(undefined);
    if (id !== reportId) setHandoffSelection(undefined);
    const next = new URLSearchParams(params);
    if (id) next.set('report', id);
    else {
      next.delete('report');
      setShowHistory(false);
    }
    if (passage === undefined) next.delete('passage');
    else next.set('passage', String(passage));
    setParams(next);
  }

  useEffect(() => {
    if (creating) return;
    const controller = new AbortController();
    const url = reportId ? `${endpoint}/${encodeURIComponent(reportId)}` : `${endpoint}?${listSearch}`;
    const timer = window.setTimeout(() => {
      void hoardJson<EvidenceReport | { reports: Summary[] }>(url, { signal: controller.signal })
        .then((response) => {
          if (!controller.signal.aborted) setData('reports' in response
            ? { route, reports: response.reports } : { route, report: response });
        }).catch(() => {
          if (!controller.signal.aborted) setData({ route, failed: true });
        });
    }, !reportId && listSearch ? 180 : 0);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [reportId, route, listSearch, creating, attempt]);

  const result = data?.route === route ? data : undefined;
  const report = result?.report;
  const receivedFrom = report?.incoming?.origin ?? report?.context?.origin;

  useEffect(() => {
    if (!report || creating || !selectedPassage) return;
    focusPassage(selectedPassage);
  }, [report, creating, selectedPassage]);

  return (
    <section lang={english ? 'en' : 'es'} className="space-y-3 rounded-xl border border-ink-700 bg-ink-800 p-3 text-sm text-ink-300">
      {creating ? (
        <ReportForm labels={labels} subjects={subjects} previous={revisionBase} initialNotePosition={revisionNotePosition}
          onSave={(saved, position) => {
            setData({ route: saved.id, report: saved });
            select(saved.id, position);
          }} onCancel={() => { setCreating(false); setRevisionBase(undefined); setRevisionNotePosition(undefined); }} />
      ) : (
        <>
          <Button size="sm" variant="secondary" onClick={() => reportId ? select() : setCreating(true)}>
            {reportId ? labels.back : labels.create}
          </Button>
          {!reportId && (
            <div className="grid gap-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <label>
                {labels.searchReports}
                <input type="search" className={field} placeholder={labels.searchHint} value={query} aria-label={labels.searchReports}
                  onChange={(event) => updateFilter('evidence_q', event.target.value)} />
              </label>
              <label>
                {labels.subject}
                <select className={field} value={subject} aria-label={labels.subject}
                  onChange={(event) => updateFilter('evidence_subject', event.target.value)}>
                  <option value="">{labels.allSubjects}</option>
                  {subjects.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </select>
              </label>
              <label className="flex items-center gap-2 py-1 sm:col-span-2">
                <input type="checkbox" checked={latest} className="shrink-0"
                  onChange={(event) => updateFilter('evidence_latest', event.target.checked ? '1' : '')} />
                {labels.latest}
              </label>
            </div>
          )}
          {!result && <p role="status">{labels.loading}</p>}
          {result?.failed && <div className="flex flex-wrap items-center gap-2">
            <p role="alert">{labels.failed}</p>
            <Button size="sm" variant="ghost" onClick={() => { setData(undefined); setAttempt((n) => n + 1); }}>{labels.retry}</Button>
          </div>}
          {result?.reports?.length === 0 && <p>{listSearch ? labels.emptySearch : labels.empty}</p>}
          {!!result?.reports?.length && <ul className="divide-y divide-ink-700">
            {result.reports.map((item) => <li key={item.id}>
              <button type="button" onClick={() => select(item.id)}
                className="block w-full break-words rounded-lg py-3 text-left hover:bg-ink-700">
                <span className="block font-medium text-amber-400 underline">{item.title}</span>
                <span className="block text-xs">{item.subjectName}</span>
              </button>
            </li>)}
          </ul>}
          {report && <article className="space-y-3">
            <div className="break-words">
              <h2 className="text-lg font-medium text-ink-100">{report.title}</h2>
              <p>{report.subjectName}</p>
              {receivedFrom && <EvidenceOrigin key={`origin-${report.id}`} origin={receivedFrom} labels={labels} />}
              <div className="flex flex-wrap items-center gap-x-3">
                <Link to={`/open/source/${encodeURIComponent(report.sourceId)}`}
                  className="inline-block py-2 text-amber-400 underline">{labels.source}</Link>
                {report.previous && <Button size="sm" variant="ghost" onClick={() => select(report.previous?.id)}>
                  {labels.previous}
                </Button>}
                <Button size="sm" variant="secondary" onClick={() => prepareRevision(report)}>
                  {labels.revise}
                </Button>
                <ReportAddress key={report.id} uri={report.reportRef.uri} labels={labels} />
                <ExportEvidence key={`export-${report.id}`} reportId={report.id} english={english} labels={labels} />
              </div>
            </div>
            <EvidenceHistory reportId={report.id} english={english} open={showHistory}
              onOpen={setShowHistory} onSelect={select} />
            {report.claim && <p className="whitespace-pre-wrap break-words text-base text-ink-100">{report.claim}</p>}
            {report.passages.length > 0 && <EvidenceFreshness key={`check-${report.id}`} reportId={report.id} check={report.check}
              english={english} onSelect={select} onRevised={(id) => select(id)} />}
            <EvidenceProof key={`proof-${report.id}`} reportId={report.id} claim={report.claim} proof={report.proof}
              english={english} onChange={(proof) => setData({ route, report: { ...report, proof } })} />
            <Button size="sm" variant="ghost" onClick={openEvidenceHandoff}>{labels.openHandoff}</Button>
            {report.passages.length > 0 && <CitationSearch key={`citation-search-${report.id}`} passages={report.passages}
              labels={labels} onSelect={(position) => select(report.id, position)} />}
            {report.questions.length > 0 && <section>
              <h3 className="font-medium text-ink-100">{labels.questions}</h3>
              <EvidenceReview key={report.id} report={report} english={english} />
            </section>}
            <section>
              <h3 className="font-medium text-ink-100">{labels.citations}</h3>
              <ol className="divide-y divide-ink-700">
                {report.passages.map((passage, index) => (
                  <CitedPassage key={index} passage={passage} labels={labels} position={index + 1}
                    total={report.passages.length} reportId={report.id} english={english}
                    address={report.passageRefs?.[index]} selected={selectedPassage === String(index + 1)} onSelect={select}
                    onSend={() => { setHandoffSelection({ reportId: report.id, position: index + 1 }); openEvidenceHandoff(); }}
                    onEdit={() => prepareRevision(report, index + 1)} />
                ))}
              </ol>
            </section>
            <ArchiveEvidence key={`archive-${report.id}`} report={report} labels={labels} />
            <PublishEvidence key={`publish-${report.id}`} report={report} labels={labels} />
            <EvidenceRelated key={`related-${report.id}`} report={report} english={english} />
            <EvidenceHandoff key={report.id} report={report} english={english}
              selection={handoffSelection?.reportId === report.id ? handoffSelection : undefined}
              onPassage={(position) => select(report.id, position)} />
          </article>}
        </>
      )}
    </section>
  );
}
