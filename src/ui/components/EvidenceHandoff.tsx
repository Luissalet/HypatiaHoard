import { useEffect, useState, type FormEvent } from 'react';
import { openFamilyAddress } from '@/data/familyOpen';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';
import type { EvidenceRef, EvidenceReport } from './EvidenceNotebook';

type Destination = 'darwin' | 'coase' | 'writer';
export interface EvidenceReceipt {
  app: Destination;
  status: 'done' | 'pending' | 'failed';
  request_id: string;
  result?: EvidenceRef;
  destination?: { project: EvidenceRef; target?: EvidenceRef };
  sentEvidence?: { claim: string; citations: { position: number; ref: EvidenceRef; source: EvidenceRef }[] };
}

const destinations = { darwin: 'Darwin', coase: 'Coase', writer: 'Writer' };
const emptyRef = { uri: '', revision: '' };
const copy = {
  es: { title: 'Enviar evidencias', application: 'Destino', claim: 'Afirmación que se envía',
        atlas: 'Proyecto en Atlas', case: 'Expediente en Coase', draft: 'Proyecto en Writer',
        address: 'Dirección', revision: 'Revisión', citations: 'Citas que se envían', send: 'Enviar informe', sent: 'Enviado',
        sentCitations: 'Citas enviadas', viewCitation: 'Ver cita', noneSent: 'Envío sin citas.',
        reuse: 'Usar destino anterior', pending: 'Pendiente', refresh: 'Consultar estado', open: 'Abrir resultado',
        error: 'El destino no ha confirmado el envío. Vuelve a intentarlo.',
        openError: 'No se ha podido abrir el resultado.' },
  en: { title: 'Send evidence', application: 'Destination', claim: 'Claim to send',
        atlas: 'Atlas project', case: 'Coase case', draft: 'Writer project',
        address: 'Address', revision: 'Revision', citations: 'Citations to send', send: 'Send report', sent: 'Sent',
        sentCitations: 'Sent citations', viewCitation: 'View citation', noneSent: 'No citations were sent.',
        reuse: 'Reuse previous destination', pending: 'Pending', refresh: 'Check status', open: 'Open result',
        error: 'The destination has not confirmed the delivery. Try again.',
        openError: 'The result could not be opened.' },
};

const field = 'mt-1 block w-full min-w-0 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ink-100';

function ReferenceFields({ title, reference, onChange, labels }: {
  title: string; reference: EvidenceRef; onChange: (value: EvidenceRef) => void; labels: typeof copy.es;
}) {
  return (
    <fieldset className="grid gap-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <legend className="mb-1 font-medium text-ink-100">{title}</legend>
      <label>{labels.address}
        <input aria-label={`${title} · ${labels.address}`} className={field} value={reference.uri}
          onChange={(event) => onChange({ ...reference, uri: event.target.value })} />
      </label>
      <label>{labels.revision}
        <input aria-label={`${title} · ${labels.revision}`} className={field} value={reference.revision}
          onChange={(event) => onChange({ ...reference, revision: event.target.value })} />
      </label>
    </fieldset>
  );
}

export function EvidenceHandoff({ report, english, onPassage, selection }: {
  report: EvidenceReport; english: boolean; onPassage: (position: number) => void;
  selection?: { position: number };
}) {
  const labels = english ? copy.en : copy.es;
  const [app, setApp] = useState<Destination>('darwin');
  const [project, setProject] = useState(emptyRef);
  const [target, setTarget] = useState(emptyRef);
  const [claim, setClaim] = useState(report.claim);
  const [excluded, setExcluded] = useState<number[]>([]);
  const passageOrder = report.passages.map((_, index) => index + 1).filter((position) => !excluded.includes(position));
  const [receipts, setReceipts] = useState(report.sent ?? []);
  const [opened, setOpened] = useState(false);
  const [ancestorReceipts, setAncestorReceipts] = useState<EvidenceReceipt[]>([]);
  const ancestorId = report.previous?.id;
  const [pending, setPending] = useState<string>();
  const [error, setError] = useState<'error' | 'openError'>();
  const path = `/notebook/library/evidence/${encodeURIComponent(report.id)}`;
  const showProject = !report.context?.project || project !== emptyRef;
  const ready = claim.trim() && (!showProject || (project.uri.trim() && project.revision.trim()))
    && (app === 'darwin' || (target.uri.trim() && target.revision.trim()));
  const earlier = [...ancestorReceipts, ...receipts].reverse().find((item) => item.app === app && item.destination)?.destination;

  useEffect(() => {
    if (!selection) return;
    setExcluded(Array.from({ length: report.passages.length }, (_, index) => index + 1)
      .filter((position) => position !== selection.position));
  }, [selection, report.passages.length]);

  useEffect(() => {
    if (!opened || !ancestorId) return;
    const controller = new AbortController();
    const url = `/notebook/library/evidence/${encodeURIComponent(ancestorId)}`;
    void hoardJson<EvidenceReport>(url, { signal: controller.signal }).then(({ sent }) => {
      if (!controller.signal.aborted) setAncestorReceipts(sent ?? []);
    }).catch(() => {
      if (!controller.signal.aborted) setAncestorReceipts([]);
    });
    return () => controller.abort();
  }, [opened, ancestorId]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending('send');
    setError(undefined);
    try {
      update(await hoardJson<EvidenceReceipt>(`${path}/send`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          app, claim, project: showProject ? project : undefined, target: app === 'darwin' ? undefined : target,
          passage_order: excluded.length ? passageOrder : undefined,
        }),
      }));
    } catch {
      setError('error');
    } finally {
      setPending(undefined);
    }
  }

  function update(receipt: EvidenceReceipt) {
    if (receipt.status === 'done' || receipt.status === 'pending') {
      setReceipts((previous) => {
        if (previous.some((item) => item.request_id === receipt.request_id)) {
          return previous.map((item) => item.request_id === receipt.request_id ? receipt : item);
        }
        return [...previous, receipt];
      });
    } else {
      setError('error');
    }
  }

  async function follow(receipt: EvidenceReceipt) {
    const { request_id, result } = receipt;
    setPending(request_id);
    setError(undefined);
    try {
      if (result) await openFamilyAddress(result.uri, result.locator);
      else update(await hoardJson<EvidenceReceipt>(`${path}/sent/${encodeURIComponent(request_id)}`, { method: 'POST' }));
    } catch {
      setError(result ? 'openError' : 'error');
    } finally {
      setPending(undefined);
    }
  }

  return (
    <details id="evidence-handoff" className="rounded-lg border border-ink-700" onToggle={(event) => {
      if (event.currentTarget.open) setOpened(true);
    }}>
      <summary className="cursor-pointer rounded-lg px-3 py-2 font-medium text-ink-100">{labels.title}</summary>
      <div className="space-y-3 px-3 pb-3">
        {!!receipts.length && (
          <ul className="divide-y divide-ink-700">
            {receipts.map((receipt) => (
              <li key={receipt.request_id} className="space-y-1 py-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>{destinations[receipt.app]} · {receipt.result ? labels.sent : labels.pending}</span>
                  <Button size="sm" variant="ghost" loading={pending === receipt.request_id} disabled={!!pending}
                    onClick={() => void follow(receipt)}>{receipt.result ? labels.open : labels.refresh}</Button>
                </div>
                {receipt.sentEvidence && <details>
                  <summary className="cursor-pointer rounded py-1 font-medium text-ink-100">
                    {labels.sentCitations} · {receipt.sentEvidence.citations.length}
                  </summary>
                  <p className="whitespace-pre-wrap break-words">{receipt.sentEvidence.claim}</p>
                  {receipt.sentEvidence.citations.length ? <ol>
                    {receipt.sentEvidence.citations.map(({ position, source, ref }) => (
                      <li key={ref.uri}>
                        <button type="button" className="min-h-9 rounded text-left text-amber-400 underline"
                          onClick={() => onPassage(position)}>
                          {[labels.viewCitation + ' ' + position, source.locator].filter(Boolean).join(' · ')}
                        </button>
                      </li>
                    ))}
                  </ol> : <p>{labels.noneSent}</p>}
                </details>}
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={submit} className="space-y-3">
          <label className="block">{labels.application}
            <select className={field} value={app} onChange={(event) => {
              setApp(event.target.value as Destination);
              setTarget(emptyRef);
            }}>
              {Object.entries(destinations).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          {!report.claim && <label className="block">{labels.claim}
            <textarea className={field} rows={2} value={claim} onChange={(event) => setClaim(event.target.value)} />
          </label>}
          {earlier && <Button type="button" size="sm" variant="ghost" onClick={() => {
            setProject(earlier.project);
            setTarget(earlier.target ?? emptyRef);
          }}>{labels.reuse}</Button>}
          {showProject && <ReferenceFields title={labels.atlas} labels={labels} reference={project} onChange={setProject} />}
          {app !== 'darwin' && <ReferenceFields title={app === 'coase' ? labels.case : labels.draft} labels={labels}
            reference={target} onChange={setTarget} />}
          <details className="rounded border border-ink-700 px-2">
            <summary className="cursor-pointer rounded py-2 font-medium text-ink-100">
              {labels.citations} · {passageOrder.length}/{report.passages.length}
            </summary>
            <ol className="divide-y divide-ink-700">
              {report.passages.map((passage, index) => {
                const position = index + 1;
                return (
                  <li key={position}>
                    <label className="flex items-start gap-2 py-2">
                      <input type="checkbox" className="mt-1 shrink-0" checked={!excluded.includes(position)}
                        onChange={(event) => {
                          const checked = event.currentTarget.checked;
                          setExcluded((previous) => checked
                            ? previous.filter((item) => item !== position) : [...previous, position]);
                        }} />
                      <span className="min-w-0 break-words">
                        <span className="block font-medium text-ink-100">
                          {[position, passage.title || passage.source.uri, passage.source.locator].filter(Boolean).join(' · ')}
                        </span>
                        <span className="block text-xs">{passage.excerpt}</span>
                      </span>
                    </label>
                  </li>
                );
              })}
            </ol>
          </details>
          {error && <p role="alert">{labels[error]}</p>}
          <Button size="sm" type="submit" disabled={!ready || !!pending} loading={pending === 'send'}>{labels.send}</Button>
        </form>
      </div>
    </details>
  );
}
