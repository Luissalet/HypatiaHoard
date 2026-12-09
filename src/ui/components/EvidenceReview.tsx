import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';
import type { EvidenceReport } from './EvidenceNotebook';

const copy = {
  es: { create: 'Crear tarjeta', answer: 'Respuesta de referencia', save: 'Guardar tarjeta',
        saved: 'Tarjeta guardada.', open: 'Abrir tarjeta', error: 'No se ha podido guardar la tarjeta.' },
  en: { create: 'Create card', answer: 'Reference answer', save: 'Save card',
        saved: 'Card saved.', open: 'Open card', error: 'The card could not be saved.' },
};

function ReviewQuestion({ question, index, reportId, savedId, labels }: {
  question: string; index: number; reportId: string; savedId?: string; labels: typeof copy.es;
}) {
  const [created, setCreated] = useState<string>();
  const [answer, setAnswer] = useState('');
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const card = created ?? savedId;

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFailed(false);
    try {
      const result = await hoardJson<{ questionId: string }>(`/notebook/library/evidence/${encodeURIComponent(reportId)}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ index, answer }),
      });
      const { syncNow } = await import('@/data/hoardSync');
      await syncNow();
      setCreated(result.questionId);
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }

  return (
    <li className="space-y-1 py-2">
      <p className="break-words text-ink-100">{question}</p>
      {card ? (
        <div className="flex flex-wrap items-center gap-x-3">
          {created && <p role="status">{labels.saved}</p>}
          <Link className="py-2 text-amber-400 underline" to={`/open/question/${encodeURIComponent(card)}`}>{labels.open}</Link>
        </div>
      ) : (
        <details>
          <summary className="cursor-pointer rounded py-2 text-amber-400">{labels.create}</summary>
          <form onSubmit={save} className="space-y-2 pb-2">
            <label className="block">
              {labels.answer}
              <textarea rows={2} value={answer} onChange={(event) => setAnswer(event.target.value)}
                className="mt-1 block w-full min-w-0 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-ink-100" />
            </label>
            {failed && <p role="alert">{labels.error}</p>}
            <Button size="sm" type="submit" disabled={!answer.trim()} loading={saving}>{labels.save}</Button>
          </form>
        </details>
      )}
    </li>
  );
}

export function EvidenceReview({ report, english }: { report: EvidenceReport; english: boolean }) {
  const labels = english ? copy.en : copy.es;
  return (
    <ul className="divide-y divide-ink-700">
      {report.questions.map((question, index) => (
        <ReviewQuestion key={index} question={question} index={index} reportId={report.id}
          savedId={report.reviewCards?.[String(index)]} labels={labels} />
      ))}
    </ul>
  );
}
