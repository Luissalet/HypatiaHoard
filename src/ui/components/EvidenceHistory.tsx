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

const copy = {
  es: { title: 'Historial de revisiones', loading: 'Cargando revisiones…', only: 'Esta es la única revisión.',
        error: 'No se ha podido cargar el historial.', retry: 'Reintentar historial', initial: 'Inicial', current: 'Actual' },
  en: { title: 'Revision history', loading: 'Loading revisions…', only: 'This is the only revision.',
        error: 'The revision history could not be loaded.', retry: 'Retry history', initial: 'Initial', current: 'Current' },
};

export function EvidenceHistory({ reportId, english, open, onOpen, onSelect }: {
  reportId: string; english: boolean; open: boolean; onOpen: (open: boolean) => void; onSelect: (id: string) => void;
}) {
  const labels = english ? copy.en : copy.es;
  const [request, setRequest] = useState(0);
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
            return (
              <li key={revision.id} aria-current={current ? 'true' : undefined}
                className="break-words py-2" style={{ paddingInlineStart: Math.min(revision.depth, 3) * 12 }}>
                {current ? <p className="font-medium text-ink-100">{revision.title}</p> : (
                  <button type="button" onClick={() => onSelect(revision.id)}
                    className="rounded py-1 text-left font-medium text-amber-400 underline">{revision.title}</button>
                )}
                <p className="text-xs">{descriptor}</p>
              </li>
            );
          })}
        </ol>}
      </div>
    </details>
  );
}
