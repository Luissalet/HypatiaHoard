import { useEffect, useState } from 'react';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';

interface Revision {
  id: string;
  title: string;
  createdAt: string;
  previousId: string | null;
  depth: number;
}

interface Citation {
  position: number;
  passage: { source: { locator?: string | null }; title?: string; excerpt: string; note?: string };
}

interface Comparison {
  fields: Partial<Record<'title' | 'claim' | 'questions' | 'statement' | 'source' | 'version' | 'formal', { before: string | string[]; after: string | string[] }>>;
  citations: {
    added: Citation[];
    removed: Citation[];
    changed: { before: Citation; after: Citation; moved: boolean; noteChanged: boolean }[];
  };
}

type SelectRevision = (id: string, passage?: number) => void;

const copy = {
  es: { title: 'Historial de revisiones', loading: 'Cargando revisiones…', only: 'Esta es la única revisión.',
        error: 'No se ha podido cargar el historial.', retry: 'Reintentar historial', initial: 'Inicial', current: 'Actual',
        compare: 'Comparar', close: 'Cerrar comparación', comparison: 'Comparación con',
        comparing: 'Cargando comparación…', compareError: 'No se ha podido cargar la comparación.',
        retryComparison: 'Reintentar comparación', noChanges: 'El contenido coincide en las dos revisiones.',
        statement: 'Enunciado', source: 'Manuscrito', version: 'Versión del manuscrito', formal: 'Formalización',
        titleField: 'Título', claim: 'Afirmación', questions: 'Preguntas pendientes', empty: 'Sin contenido',
        base: 'Revisión elegida', opened: 'Revisión abierta', added: 'Cita añadida', removed: 'Cita retirada',
        moved: 'Cambió de orden', noteChanged: 'Cambió la nota', viewCitation: 'Ver cita' },
  en: { title: 'Revision history', loading: 'Loading revisions…', only: 'This is the only revision.',
        error: 'The revision history could not be loaded.', retry: 'Retry history', initial: 'Initial', current: 'Current',
        compare: 'Compare', close: 'Close comparison', comparison: 'Comparison with',
        comparing: 'Loading comparison…', compareError: 'The comparison could not be loaded.',
        retryComparison: 'Retry comparison', noChanges: 'Both revisions have the same content.',
        statement: 'Statement', source: 'Manuscript', version: 'Manuscript version', formal: 'Formalization',
        titleField: 'Title', claim: 'Claim', questions: 'Open questions', empty: 'No content',
        base: 'Selected revision', opened: 'Open revision', added: 'Citation added', removed: 'Citation removed',
        moved: 'Order changed', noteChanged: 'Note changed', viewCitation: 'View citation' },
};

function FieldValue({ value, empty }: { value: string | string[]; empty: string }) {
  if (Array.isArray(value) && value.length) {
    return <ul className="list-disc space-y-1 ps-4">{value.map((text, index) => <li key={index}>{text}</li>)}</ul>;
  }
  return <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{typeof value === 'string' && value ? value : empty}</p>;
}

function CitationSummary({ citation }: { citation: Citation }) {
  const { passage } = citation;
  return <div className="min-w-0">
    {(passage.title || passage.source.locator) && <p className="text-xs">
      {[passage.title, passage.source.locator].filter(Boolean).join(' · ')}
    </p>}
    <p className="whitespace-pre-wrap">{passage.excerpt}</p>
  </div>;
}

function RevisionComparison({ reportId, base, onSelect, labels }: {
  reportId: string; base: Revision; onSelect: SelectRevision; labels: typeof copy.es;
}) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Comparison | null>();
  useEffect(() => {
    const controller = new AbortController();
    const url = `/notebook/library/evidence/${encodeURIComponent(reportId)}/compare?base=${encodeURIComponent(base.id)}`;
    void hoardJson<Comparison>(url, { signal: controller.signal }).then((comparison) => {
      if (!controller.signal.aborted) setResult(comparison);
    }).catch(() => {
      if (!controller.signal.aborted) setResult(null);
    });
    return () => controller.abort();
  }, [reportId, base.id, attempt]);

  const fields = [['title', labels.titleField], ['claim', labels.claim], ['questions', labels.questions],
    ['statement', labels.statement], ['source', labels.source], ['version', labels.version], ['formal', labels.formal]] as const;
  const { added = [], removed = [], changed = [] } = result?.citations ?? {};
  const pair = 'grid min-w-0 gap-2 sm:grid-cols-2';

  function citationButton(id: string, citation: Citation, label: string) {
    const title = `${labels.viewCitation} ${citation.position} · ${label}`;
    return <button type="button" className="rounded py-1 text-left text-amber-400 underline"
      onClick={() => onSelect(id, citation.position)}>{title}</button>;
  }

  return <section aria-label={`${labels.comparison} ${base.title}`} className="my-2 space-y-2 rounded border border-ink-700 p-2">
    {result === undefined && <p role="status">{labels.comparing}</p>}
    {result === null && <div className="flex flex-wrap items-center gap-2">
      <p role="alert">{labels.compareError}</p>
      <Button size="sm" variant="ghost" onClick={() => { setResult(undefined); setAttempt((count) => count + 1); }}>
        {labels.retryComparison}
      </Button>
    </div>}
    {result && <>
      {!Object.keys(result.fields).length && !added.length && !removed.length && !changed.length && <p>{labels.noChanges}</p>}
      {fields.map(([key, title]) => {
        const field = result.fields[key];
        if (!field) return null;
        return <div key={key} className="border-b border-ink-700 pb-2">
          <h4 className="font-medium text-ink-100">{title}</h4>
          <div className={pair}>
            <div><p className="text-xs">{labels.base}</p><FieldValue value={field.before} empty={labels.empty} /></div>
            <div><p className="text-xs">{labels.opened}</p><FieldValue value={field.after} empty={labels.empty} /></div>
          </div>
        </div>;
      })}
      {[...removed.map((citation) => ({ citation, id: base.id, label: labels.base, change: labels.removed })),
        ...added.map((citation) => ({ citation, id: reportId, label: labels.opened, change: labels.added }))]
        .map(({ citation, id, label, change }) => (
          <div key={`${id}:${citation.position}`} className="border-b border-ink-700 pb-2">
            <h4 className="font-medium text-ink-100">{change}</h4>
            <CitationSummary citation={citation} />
            {citationButton(id, citation, label)}
          </div>
        ))}
      {changed.map(({ before, after, moved, noteChanged }) => (
        <div key={after.position} className="border-b border-ink-700 pb-2">
          <h4 className="font-medium text-ink-100">
            {[moved && labels.moved, noteChanged && labels.noteChanged].filter(Boolean).join(' · ')}
          </h4>
          <CitationSummary citation={after} />
          <div className={pair}>
            <div>
              {noteChanged && <FieldValue value={before.passage.note ?? ''} empty={labels.empty} />}
              {citationButton(base.id, before, labels.base)}
            </div>
            <div>
              {noteChanged && <FieldValue value={after.passage.note ?? ''} empty={labels.empty} />}
              {citationButton(reportId, after, labels.opened)}
            </div>
          </div>
        </div>
      ))}
    </>}
  </section>;
}

export function EvidenceHistory({ reportId, english, open, onOpen, onSelect }: {
  reportId: string; english: boolean; open: boolean; onOpen: (open: boolean) => void; onSelect: SelectRevision;
}) {
  const labels = english ? copy.en : copy.es;
  const [request, setRequest] = useState(0);
  const [comparison, setComparison] = useState<{ report: string; base: string }>();
  const [result, setResult] = useState<{ id: string; request: number; revisions: Revision[] | null }>();
  const revisions = result?.id === reportId && result.request === request ? result.revisions : undefined;
  const format = new Intl.DateTimeFormat(english ? 'en-GB' : 'es-ES', { dateStyle: 'medium', timeStyle: 'medium' });

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const url = `/notebook/library/evidence/${encodeURIComponent(reportId)}/history`;
    void hoardJson<{ revisions: Revision[] }>(url, { signal: controller.signal })
      .then(({ revisions }) => {
        if (!controller.signal.aborted) setResult({ id: reportId, request, revisions });
      }).catch(() => {
        if (!controller.signal.aborted) setResult({ id: reportId, request, revisions: null });
      });
    return () => controller.abort();
  }, [reportId, open, request]);

  return (
    <details className="rounded-lg border border-ink-700" open={open}
      onToggle={(event) => onOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer rounded-lg px-3 py-2 font-medium text-ink-100">{labels.title}</summary>
      <div className="px-3 pb-3">
        {revisions === undefined && <p role="status">{labels.loading}</p>}
        {revisions === null && <div className="flex flex-wrap items-center gap-2">
          <p role="alert">{labels.error}</p>
          <Button size="sm" variant="ghost" onClick={() => setRequest((count) => count + 1)}>{labels.retry}</Button>
        </div>}
        {revisions && revisions.length <= 1 && <p>{labels.only}</p>}
        {revisions && revisions.length > 1 && <ol className="divide-y divide-ink-700">
          {revisions.map((revision) => {
            const date = new Date(revision.createdAt);
            const current = revision.id === reportId;
            const descriptor = [Number.isNaN(date.valueOf()) ? null : format.format(date),
              !revision.previousId && labels.initial, current && labels.current].filter(Boolean).join(' · ');
            const comparing = comparison?.report === reportId && comparison.base === revision.id;
            return (
              <li key={revision.id} aria-current={current ? 'true' : undefined}
                className="break-words py-2" style={{ paddingInlineStart: Math.min(revision.depth, 3) * 12 }}>
                {current ? <p className="font-medium text-ink-100">{revision.title}</p> : (
                  <button type="button" onClick={() => onSelect(revision.id)}
                    className="rounded py-1 text-left font-medium text-amber-400 underline">{revision.title}</button>
                )}
                <p className="text-xs">{descriptor}</p>
                {!current && <button type="button" aria-expanded={comparing}
                  className="rounded py-1 text-left text-amber-400 underline"
                  onClick={() => setComparison(comparing ? undefined : { report: reportId, base: revision.id })}>
                  {comparing ? labels.close : labels.compare}
                </button>}
                {open && comparing && <RevisionComparison key={`${reportId}:${revision.id}`} reportId={reportId}
                  base={revision} labels={labels} onSelect={onSelect} />}
              </li>
            );
          })}
        </ol>}
      </div>
    </details>
  );
}
