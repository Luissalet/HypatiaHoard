import { useState, type FormEvent } from 'react';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';

export interface ProofState {
  level: 'compiled' | 'compiled_partial' | 'compiled_unlinked' | 'check_failed' | 'formalization_unchecked' | 'manuscript';
  label: string;
  statement: string;
  manuscript: { version: string; url: string };
  formalization: { available: boolean; url: string; path: string; theorem: string; coverage: 'none' | 'partial' | 'complete' };
  check: {
    result: 'passed' | 'failed' | 'not_run'; current: boolean; stale: string[]; at?: string; reason?: string;
    tool?: string; tool_version?: string; holes?: number; axioms?: string[]; files?: number; seconds?: number;
    theorem_found?: boolean;
  };
  note: string;
  warning?: string;
  identity?: { status: 'verified' | 'refuted' | 'unsupported'; difference?: string; engine?: string; attemptedAt: string };
  caveat?: string;
}

const copy = {
  es: {
    identity: 'Comprobar igualdad', verified: 'Identidad polinómica comprobada', refuted: 'La igualdad no es una identidad',
    unsupported: 'No se pudo comprobar este enunciado como identidad polinómica.', delta: 'Diferencia',
    hint: 'Compara el enunciado completo en ℚ[x], por ejemplo (x+1)^2 = x^2+2*x+1. El cálculo es independiente del fichero formal.',
    title: 'Comprobación del resultado', manuscript: 'Manuscrito publicado', formal: 'Formalización disponible',
    check: 'Comprobación local ejecutada', none: 'No', statement: 'Enunciado', version: 'Versión',
    manuscriptUrl: 'Enlace al manuscrito', formalUrl: 'Enlace al artefacto formal', formalPath: 'Carpeta o fichero local', theorem: 'Declaración que enuncia el resultado',
    theoremFound: 'declaración encontrada', theoremMissing: 'declaración no encontrada',
    coverage: 'Cobertura declarada', coverages: { none: 'Ninguna', partial: 'Parcial', complete: 'Completa' },
    save: 'Guardar', run: 'Ejecutar comprobación local', running: 'Comprobando…', edit: 'Editar datos',
    results: { passed: 'Pasa', failed: 'Falla', not_run: 'No ejecutada' }, holes: 'huecos (sorry/admit)',
    axioms: 'axiomas añadidos', stale: { statement: 'el enunciado ha cambiado', files: 'los ficheros han cambiado', missing: 'los ficheros ya no están',
      version: 'la versión ha cambiado', manuscript_url: 'el enlace al manuscrito ha cambiado', formal_url: 'el enlace formal ha cambiado',
      formal_path: 'la ruta ha cambiado', formal_coverage: 'la cobertura ha cambiado', formal_theorem: 'la declaración ha cambiado' }, staleLead: 'Comprobación anterior desactualizada:', failed: 'No se ha podido guardar.',
  },
  en: {
    identity: 'Check equality', verified: 'Polynomial identity verified', refuted: 'The equality is not an identity',
    unsupported: 'This statement could not be checked as a polynomial identity.', delta: 'Difference',
    hint: 'Checks the entire statement in ℚ[x], e.g. (x+1)^2 = x^2+2*x+1. The check is independent of the formal file.',
    title: 'Result check', manuscript: 'Published manuscript', formal: 'Formalization available',
    check: 'Local check run', none: 'No', statement: 'Statement', version: 'Version',
    manuscriptUrl: 'Manuscript link', formalUrl: 'Formal artifact link', formalPath: 'Local folder or file', theorem: 'Declaration that states the result',
    theoremFound: 'declaration found', theoremMissing: 'declaration not found',
    coverage: 'Declared coverage', coverages: { none: 'None', partial: 'Partial', complete: 'Complete' },
    save: 'Save', run: 'Run local check', running: 'Checking…', edit: 'Edit details',
    results: { passed: 'Passes', failed: 'Fails', not_run: 'Not run' }, holes: 'holes (sorry/admit)',
    axioms: 'added axioms', stale: { statement: 'the statement changed', files: 'the files changed', missing: 'the files are gone',
      version: 'the version changed', manuscript_url: 'the manuscript link changed', formal_url: 'the formal link changed',
      formal_path: 'the path changed', formal_coverage: 'the coverage changed', formal_theorem: 'the declaration changed' }, staleLead: 'Earlier check is stale:', failed: 'Could not save.',
  },
};

const field = 'mt-1 block w-full min-w-0 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-ink-100';

const tone: Record<ProofState['level'], string> = {
  compiled: 'border-emerald-600 text-emerald-300', compiled_partial: 'border-amber-500 text-amber-300',
  compiled_unlinked: 'border-amber-500 text-amber-300',
  check_failed: 'border-rose-600 text-rose-300', formalization_unchecked: 'border-amber-500 text-amber-300',
  manuscript: 'border-ink-600 text-ink-200',
};

export function EvidenceProof({ reportId, claim, proof, english, onChange }: {
  reportId: string; claim: string; proof?: ProofState; english: boolean; onChange: (proof: ProofState) => void;
}) {
  const labels = english ? copy.en : copy.es;
  const levels = { compiled: 'Compiles here, linked declaration', compiled_partial: 'Partial formalization compiles',
    compiled_unlinked: 'Compiles here, not linked to the statement', check_failed: 'Local check failed',
    formalization_unchecked: 'Formalization available, unchecked', manuscript: 'Manuscript only' };
  const [editing, setEditing] = useState(!proof);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [form, setForm] = useState({
    statement: proof?.statement && proof.statement !== claim ? proof.statement : '',
    version: proof?.manuscript.version || '', manuscript_url: proof?.manuscript.url || '',
    formal_url: proof?.formalization.url || '', formal_path: proof?.formalization.path || '',
    formal_theorem: proof?.formalization.theorem || '',
    formal_coverage: proof?.formalization.coverage || 'none', note: proof?.note || '',
  });
  const endpoint = `/notebook/library/evidence/${encodeURIComponent(reportId)}/proof`;
  const bind = (key: keyof typeof form) => (event: { target: { value: string } }) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(labels.save); setError('');
    try {
      onChange(await hoardJson<ProofState>(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form) }));
      setEditing(false);
    } catch { setError(labels.failed); } finally { setBusy(''); }
  };
  const run = async (operation: 'check' | 'identity') => {
    setBusy(labels.running); setError('');
    try { onChange(await hoardJson<ProofState>(`${endpoint}/${operation}`, { method: 'POST' })); }
    catch (failure) { setError(failure instanceof Error ? failure.message : labels.failed); } finally { setBusy(''); }
  };
  const check = proof?.check;

  return (
    <details className="[overflow-wrap:anywhere] rounded-lg border border-ink-700" open={!!proof}>
      <summary className="cursor-pointer rounded-lg px-3 py-2 font-medium text-ink-100">
        {labels.title}{proof && <span className={`ml-2 rounded border px-2 py-0.5 text-xs ${tone[proof.level]}`}
          data-testid="proof-level">{english ? levels[proof.level] : proof.label}</span>}
      </summary>
      <div className="space-y-3 px-3 pb-3">
        {proof && <dl className="grid gap-1 text-sm sm:grid-cols-[14rem_1fr]">
          <dt className="text-ink-300">{labels.manuscript}</dt>
          <dd>{proof.manuscript.url ? <a className="underline" href={proof.manuscript.url} target="_blank" rel="noreferrer">
            {proof.manuscript.version || proof.manuscript.url}</a> : (proof.manuscript.version || labels.none)}</dd>
          <dt className="text-ink-300">{labels.formal}</dt>
          <dd>{proof.formalization.available
            ? <>{labels.coverages[proof.formalization.coverage]}{proof.formalization.url && <> · <a className="underline"
                href={proof.formalization.url} target="_blank" rel="noreferrer">{labels.formalUrl}</a></>}</>
            : labels.none}</dd>
          <dt className="text-ink-300">{labels.check}</dt>
          <dd>{check?.current ? labels.results[check.result] : labels.results.not_run}
            {check?.current && check.result !== 'not_run' && <> · {check.tool_version || check.tool} · {check.holes ?? 0} {labels.holes}
              {!!check.axioms?.length && <> · {check.axioms.length} {labels.axioms}</>}
              {proof.formalization.theorem && <> · {proof.formalization.theorem}: {check.theorem_found ? labels.theoremFound : labels.theoremMissing}</>}{check.at && <> · {check.at}</>}</>}
            {check?.current && check.reason && <> · {check.reason}</>}</dd>
        </dl>}
        {proof && <p className="whitespace-pre-wrap text-sm text-ink-200"><span className="text-ink-300">{labels.statement}: </span>{proof.statement}</p>}
        {proof && !editing && <div className="space-y-2 border-t border-ink-700 pt-2 text-sm">
          <p>{labels.hint}</p>
          {proof.identity && <div role="status">
            <p className="font-medium text-ink-100">{labels[proof.identity.status]}</p>
            {proof.identity.engine && <p>{proof.identity.engine} · {labels.delta} = <code>{proof.identity.difference}</code></p>}
            <time className="text-xs" dateTime={proof.identity.attemptedAt}>{new Date(proof.identity.attemptedAt).toLocaleString()}</time>
          </div>}
          <Button size="sm" type="button" disabled={!!busy} onClick={() => run('identity')}>{labels.identity}</Button>
        </div>}
        {!!check?.stale?.length && <p className="text-sm text-amber-300">{labels.staleLead} {check.stale.map((key) =>
          labels.stale[key as keyof typeof labels.stale] || key).join(', ')}.</p>}
        {proof?.warning && <p className="text-sm text-amber-300" role="note">{english
          ? 'A formal file alone is insufficient to establish the result.' : proof.warning}</p>}
        {proof?.caveat && <p className="text-sm text-ink-300" role="note">{english
          ? 'Confirm that the linked declaration matches the published statement. Compilation only checks the formal files.'
          : proof.caveat}</p>}
        {error && <p role="alert" className="text-sm text-rose-300">{error}</p>}
        <div className="flex flex-wrap gap-2">
          {proof?.formalization.path && <Button type="button" size="sm" variant="secondary" disabled={!!busy} onClick={() => run('check')}>
            {busy === labels.running ? labels.running : labels.run}</Button>}
          {proof && !editing && <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(true)}>{labels.edit}</Button>}
        </div>
        {editing && <form className="grid gap-2 text-sm" onSubmit={save} aria-label={labels.title}>
          <label className="grid gap-1">{labels.statement}
            <textarea className={`${field} min-h-16`} value={form.statement} placeholder={claim} onChange={bind('statement')} /></label>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="grid gap-1">{labels.version}<input className={field} value={form.version} onChange={bind('version')} /></label>
            <label className="grid gap-1">{labels.manuscriptUrl}<input className={field} value={form.manuscript_url} onChange={bind('manuscript_url')} /></label>
            <label className="grid gap-1">{labels.formalUrl}<input className={field} value={form.formal_url} onChange={bind('formal_url')} /></label>
            <label className="grid gap-1">{labels.formalPath}<input className={field} value={form.formal_path} onChange={bind('formal_path')} /></label>
            <label className="grid gap-1">{labels.theorem}<input className={field} value={form.formal_theorem} onChange={bind('formal_theorem')} /></label>
            <label className="grid gap-1">{labels.coverage}
              <select className={field} value={form.formal_coverage} onChange={bind('formal_coverage')}>
                {(['none', 'partial', 'complete'] as const).map((key) => <option key={key} value={key}>{labels.coverages[key]}</option>)}
              </select></label>
          </div>
          <div><Button size="sm" type="submit" disabled={!!busy}>{labels.save}</Button></div>
        </form>}
      </div>
    </details>
  );
}
