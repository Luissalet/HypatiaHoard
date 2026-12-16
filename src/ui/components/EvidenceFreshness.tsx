import { useState } from 'react';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';

type State = 'current' | 'kept' | 'changed' | 'missing' | 'unavailable' | 'unsupported';

export interface FreshnessState {
  checkedAt: string;
  outdated: number;
  passages: { position: number; state: State; current_excerpt?: string }[];
}

const copy = {
  es: {
    check: 'Comprobar si las citas siguen vigentes', checked: 'Comprobado', fine: 'Todas las citas comprobadas siguen vigentes.',
    outdated: (n: number) => (n === 1 ? '1 cita desfasada' : `${n} citas desfasadas`), error: 'No se han podido comprobar las citas. Reintenta.',
    update: 'Guardar una revisión con el texto actual', updateError: 'No se ha podido guardar la revisión.', citation: 'Cita', now: 'Ahora dice:',
    states: { current: 'Vigente', kept: 'Vigente: cambió el documento, no la cita', changed: 'Ha cambiado', missing: 'Ya no aparece en su fuente',
              unavailable: 'Su app no responde', unsupported: 'Su app no permite comprobarla' },
  },
  en: {
    check: 'Check the citations still hold', checked: 'Checked', fine: 'Every citation checked is still current.',
    outdated: (n: number) => (n === 1 ? '1 outdated citation' : `${n} outdated citations`), error: 'The citations could not be checked. Try again.',
    update: 'Save a revision with the current text', updateError: 'The revision could not be saved.', citation: 'Citation', now: 'It now says:',
    states: { current: 'Current', kept: 'Current: the document changed, the quote did not', changed: 'Changed', missing: 'No longer in its source',
              unavailable: 'Its app does not answer', unsupported: 'Its app cannot check it' },
  },
};

/** Cited passages against their sources as they are now, and one step to a revision that carries the corrected text. */
export function EvidenceFreshness({ reportId, check, english, onSelect, onRevised }: {
  reportId: string; check?: FreshnessState; english: boolean;
  onSelect: (id: string, position: number) => void; onRevised: (id: string) => void;
}) {
  const labels = english ? copy.en : copy.es;
  const [result, setResult] = useState(check);
  const [busy, setBusy] = useState<'check' | 'refresh'>();
  const [error, setError] = useState('');
  const url = `/notebook/library/evidence/${encodeURIComponent(reportId)}`;
  const notable = result?.passages.filter((item) => item.state !== 'current') ?? [];
  const updatable = result?.passages.some((item) => item.state === 'changed');

  async function run(action: 'check' | 'refresh') {
    setBusy(action);
    setError('');
    try {
      if (action === 'check') setResult(await hoardJson<FreshnessState>(`${url}/check`, { method: 'POST' }));
      else {
        const saved = await hoardJson<{ id: string }>(`${url}/refresh`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
        });
        onRevised(saved.id);
      }
    } catch {
      setError(action === 'check' ? labels.error : labels.updateError);
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <section aria-label={labels.check} className={`space-y-2 ${result?.outdated ? 'rounded-lg border border-amber-500/60 p-3' : ''}`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Button size="sm" variant="secondary" loading={busy === 'check'} onClick={() => void run('check')}>{labels.check}</Button>
        {result && <p role="status">{result.outdated ? <strong className="text-amber-400">{labels.outdated(result.outdated)}</strong>
          : !notable.length && labels.fine}{' '}
          <span className="text-xs">{labels.checked} {new Date(result.checkedAt).toLocaleString(english ? 'en-GB' : 'es-ES', { dateStyle: 'medium', timeStyle: 'short' })}</span></p>}
      </div>
      {notable.length > 0 && <ul className="space-y-2">
        {notable.map((item) => <li key={item.position} className="break-words">
          <button type="button" className="rounded py-1 text-left text-amber-400 underline" onClick={() => onSelect(reportId, item.position)}>
            {labels.citation} {item.position}</button>{' · '}{labels.states[item.state]}
          {item.current_excerpt && <blockquote className="mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap border-l-2 border-ink-700 pl-2">
            <span className="font-medium text-ink-100">{labels.now}</span> {item.current_excerpt}</blockquote>}
        </li>)}
      </ul>}
      {updatable && <Button size="sm" loading={busy === 'refresh'} onClick={() => void run('refresh')}>{labels.update}</Button>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
