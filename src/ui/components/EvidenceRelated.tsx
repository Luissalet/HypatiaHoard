import { useEffect, useState } from 'react';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';
import type { EvidenceReport } from './EvidenceNotebook';
import { FamilyResults, type FamilyItem } from './FamilyLibrarySearch';

const copy = {
  es: { title: 'Relacionado', searching: 'Buscando en la memoria central…',
        empty: 'No se ha encontrado material relacionado.', error: 'La consulta a la memoria central no se ha completado.',
        retry: 'Reintentar búsqueda' },
  en: { title: 'Related material', searching: 'Searching central memory…',
        empty: 'No related material was found.', error: 'The central memory search did not complete.',
        retry: 'Retry search' },
};

export function EvidenceRelated({ report, english }: { report: EvidenceReport; english: boolean }) {
  const labels = english ? copy.en : copy.es;
  const [started, setStarted] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<FamilyItem[] | null>();

  useEffect(() => {
    if (!started) return;
    const controller = new AbortController();
    const url = `/notebook/library/evidence/${encodeURIComponent(report.id)}/related`;
    void hoardJson<{ available: boolean; items: FamilyItem[] }>(url, { signal: controller.signal })
      .then(({ available, items }) => {
        if (!controller.signal.aborted) setResult(available ? items : null);
      }).catch(() => {
        if (!controller.signal.aborted) setResult(null);
      });
    return () => controller.abort();
  }, [report.id, started, attempt]);

  return (
    <details className="rounded-lg border border-ink-700" onToggle={(event) => {
      if (event.currentTarget.open) setStarted(true);
    }}>
      <summary className="cursor-pointer rounded-lg px-3 py-2 font-medium text-ink-100">{labels.title}</summary>
      <div className="px-3 pb-3">
        {result === undefined && <p role="status">{labels.searching}</p>}
        {result === null && <div className="flex flex-wrap items-center gap-2">
          <p role="alert">{labels.error}</p>
          <Button size="sm" variant="ghost" onClick={() => { setResult(undefined); setAttempt((n) => n + 1); }}>
            {labels.retry}
          </Button>
        </div>}
        {result?.length === 0 && <p>{labels.empty}</p>}
        {!!result?.length && <FamilyResults subject={report.subjectId} english={english} items={result} />}
      </div>
    </details>
  );
}
