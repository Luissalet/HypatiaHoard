import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { v4 as uuidv4 } from 'uuid';
import { db } from '@/data/db';
import { subjectRepo } from '@/data/repos';
import { useStore } from '@/ui/store';
import { deliverableRepo, gradingConfigRepo } from '@/data/deliverableRepo';
import { useHoardMode } from '@/data/hoardMode';
import { calcGradeBreakdown } from '@/domain/grading';
import { isDeliverableCompleted } from '@/domain/models';
import type { Deliverable, DeliverableStatus, DeliverableType, Subject, SubjectGradingConfig } from '@/domain/models';
import { Button, Modal } from '@/ui/components';
import { useFamilyArrival, hoardThing } from '@/ui/components/FamilyAddress';
import { MenuButton } from '@/ui/components/Menu';
import { PageHead } from '@/ui/components/PageHead';
import { StudyCalendarPanel } from '@/ui/components/StudyCalendarPanel';
import { NewSubject } from '@/ui/shell/NewSubject';
import { dayText, daysTo, inDays, localDay } from '@/ui/shell/appData';

const STATUS: Record<DeliverableStatus, string> = { pending: 'Pendiente', in_progress: 'En progreso', done: 'Hecho', submitted: 'Entregado' };
const TYPE: Record<DeliverableType, string> = { activity: 'Actividad', test: 'Test', exam: 'Examen', otro: 'Otro' };
const fmt = (n: number) => String(Math.round(n * 100) / 100).replace('.', ',');
const number = (text: string) => { const n = parseFloat(text.replace(',', '.')); return Number.isNaN(n) ? undefined : n; };

function normalize(s: string): string {
  return s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim();
}

function matchSubject(name: string, subjects: Subject[]): Subject | undefined {
  const n = normalize(name);
  return subjects.find((s) => normalize(s.name).includes(n) || n.includes(normalize(s.name)));
}

function parseGrade(raw: string): number | undefined {
  const cleaned = raw.replace(',', '.');
  const n = parseFloat(cleaned);
  return isNaN(n) ? undefined : n;
}

function parseDateES(raw: string): string | undefined {
  if (!raw) return undefined;
  const parts = raw.split('/');
  if (parts.length !== 3) return undefined;
  const [d, m, y] = parts;
  return `${y.padStart(4, '20')}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`;
}

function isTestName(name: string) {
  return /^test/i.test(name.trim());
}

// ─── CSV Import ───────────────────────────────────────────────────────────────

async function importFromCSV(
  csvText: string,
  subjects: Subject[],
  defaultTestPts: number,
): Promise<{ created: number; skipped: number }> {
  const lines = csvText.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n');
  const headerLine = lines[0];
  const headers = parseCSVRow(headerLine).map((h) => normalize(h));

  const idx = {
    subject: headers.findIndex((h) => h.includes('asignatura')),
    name: headers.findIndex((h) => h.includes('actividad') || h.includes('nombre')),
    start: headers.findIndex((h) => h === 'inicio'),
    end: headers.findIndex((h) => h === 'fin'),
    completed: headers.findIndex((h) => h.includes('entregado')),
    grade: headers.findIndex((h) => h === 'nota'),
  };

  const batchNow = new Date().toISOString();
  let created = 0;
  let skipped = 0;

  for (let i = 1; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) { skipped++; continue; }

    const row = parseCSVRow(line);
    const subjectName = row[idx.subject] ?? '';
    const name = row[idx.name] ?? '';
    if (!subjectName || !name) { skipped++; continue; }

    const subject = matchSubject(subjectName, subjects);
    if (!subject) { skipped++; continue; }

    const type: 'activity' | 'test' = isTestName(name) ? 'test' : 'activity';
    const wasCompleted = (row[idx.completed] ?? '').toUpperCase() === 'TRUE';
    const grade = parseGrade(row[idx.grade] ?? '');
    const dueDate = parseDateES(row[idx.end] ?? '');
    const startDate = parseDateES(row[idx.start] ?? '');

    // Determinar status a partir del CSV
    let status: DeliverableStatus = 'pending';
    if (wasCompleted && grade != null) status = 'submitted';
    else if (wasCompleted) status = 'done';

    const deliverable: Deliverable = {
      id: uuidv4(),
      subjectId: subject.id,
      name,
      type,
      startDate,
      dueDate,
      status,
      grade: wasCompleted && grade != null ? grade : undefined,
      continuousPoints: type === 'test' ? defaultTestPts : 0,
      createdAt: batchNow,
      updatedAt: batchNow,
    };

    try {
      await db.deliverables.add(deliverable);
      created++;
    } catch {
      skipped++;
    }
  }

  return { created, skipped };
}

/** Simple CSV row parser that handles quoted fields. */
function parseCSVRow(line: string): string[] {
  const result: string[] = [];
  let inQuote = false;
  let cell = '';
  for (let i = 0; i <= line.length; i++) {
    const ch = i < line.length ? line[i] : ',';
    if (ch === '"') { inQuote = !inQuote; continue; }
    if (ch === ',' && !inQuote) { result.push(cell.trim()); cell = ''; }
    else cell += ch;
  }
  return result;
}

// ─── Page ─────────────────────────────────────────────────────────────────────

type Draft = Pick<Deliverable, 'subjectId' | 'name' | 'type' | 'dueDate' | 'dueTime' | 'continuousPoints'> & { id?: string };

export function DeliverablesPage() {
  const hoard = useHoardMode();
  const [params, setParams] = useSearchParams();
  const requestedItem = params.get('item');
  const subjectId = params.get('subject') ?? '';
  const [subjects, setSubjects] = useState<Subject[] | null>(null);
  const [all, setAll] = useState<Deliverable[]>([]);
  const [configs, setConfigs] = useState<Record<string, SubjectGradingConfig>>({});
  const [chosenId, setChosenId] = useState<string | null>(requestedItem);
  const [past, setPast] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [creating, setCreating] = useState(false);
  const [notice, setNotice] = useState('');
  const csvInput = useRef<HTMLInputElement>(null);
  const [target, setTarget] = useState<HTMLElement | null>(null);
  const announcement = useFamilyArrival(target, all.find((d) => d.id === requestedItem)?.name ?? '');

  const load = async () => {
    const [found, items] = await Promise.all([subjectRepo.getAll(), db.deliverables.toArray()]);
    setSubjects(found);
    setAll(items);
    setConfigs(Object.fromEntries(await Promise.all(found.map(async (s) => [s.id, await gradingConfigRepo.get(s.id)] as const))));
  };
  const rev = useStore((st) => st.hoardStatus?.rev);
  useEffect(() => { void load(); }, [rev]);

  const change = async (id: string, patch: Partial<Deliverable>) => {
    await deliverableRepo.update(id, patch);
    setAll((prev) => prev.map((d) => (d.id === id ? { ...d, ...patch } : d)));
  };
  const names = useMemo(() => Object.fromEntries((subjects ?? []).map((s) => [s.id, s])) as Record<string, Subject>, [subjects]);
  const today = localDay();
  const inSubject = all.filter((d) => !subjectId || d.subjectId === subjectId);
  const finished = inSubject.filter((d) => isDeliverableCompleted(d.status));
  const rows = inSubject.filter((d) => past || d.id === requestedItem || !isDeliverableCompleted(d.status))
    .sort((a, b) => (a.dueDate ?? '9999').localeCompare(b.dueDate ?? '9999') || (a.dueTime ?? '').localeCompare(b.dueTime ?? ''));
  const chosen = rows.find((d) => d.id === chosenId) ?? rows[0];
  const cardSubject = subjectId || chosen?.subjectId || subjects?.[0]?.id || '';

  const save = async () => {
    if (!draft?.name.trim()) return;
    const { id, ...data } = { ...draft, name: draft.name.trim(), dueDate: draft.dueDate || undefined, dueTime: draft.dueTime || undefined };
    if (id) await change(id, data);
    else {
      const made = await deliverableRepo.create({ ...data, status: 'pending' });
      setAll((prev) => [...prev, made]);
      setChosenId(made.id);
    }
    setDraft(null);
  };
  const remove = async (d: Deliverable) => {
    if (!confirm(`¿Eliminar «${d.name}»?`)) return;
    await deliverableRepo.delete(d.id);
    setAll((prev) => prev.filter((x) => x.id !== d.id));
  };
  const importCsv = async (file: File) => {
    try {
      const { created, skipped } = await importFromCSV(await file.text(), subjects ?? [], configs[cardSubject]?.testContinuousPoints ?? 0);
      setNotice(`${created} importadas${skipped ? `, ${skipped} sin asignatura o sin nombre` : ''}`);
      await load();
    } catch { setNotice('No se ha podido leer el CSV'); }
  };
  const clear = async () => {
    const name = names[subjectId]?.name;
    if (!subjectId || !confirm(`¿Eliminar las ${inSubject.length} entregas de ${name}?`)) return;
    await deliverableRepo.deleteBySubject(subjectId);
    await load();
  };
  const startNew = (type: DeliverableType) => setDraft({ subjectId: cardSubject, name: '', type, continuousPoints: type === 'test' ? configs[cardSubject]?.testContinuousPoints ?? 0 : 0 });

  if (!subjects) return null;
  if (!subjects.length) {
    return <><PageHead title="Entregas" /><div className="h-vacio"><b>No hay asignaturas</b><Button onClick={() => setCreating(true)}>Nueva asignatura</Button></div><NewSubject open={creating} onClose={() => setCreating(false)} /></>;
  }
  return (
    <div className="flex h-full flex-col">
      <PageHead title="Entregas">
        <select className="h-sel max-w-[220px]" aria-label="Asignatura" value={subjectId} onChange={(e) => setParams(e.target.value ? { subject: e.target.value } : {}, { replace: true })}>
          <option value="">Todas las asignaturas</option>{subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
        <MenuButton label="Más acciones" items={() => [
          { label: 'Añadir examen', onSelect: () => startNew('exam') },
          { label: 'Importar CSV', onSelect: () => csvInput.current?.click() },
          ...(subjectId && inSubject.length ? [{ label: 'Eliminar todas', danger: true, onSelect: () => void clear() }] : [])]} />
        <button type="button" className="h-btn" onClick={() => startNew('activity')}>Añadir entrega</button>
        <input ref={csvInput} type="file" accept=".csv" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={(e) => { const f = e.target.files?.[0]; if (f) void importCsv(f); e.target.value = ''; }} />
      </PageHead>
      <span className="sr-only" role="status">{announcement}</span>
      {notice && <div className="h-aviso" role="status"><span className="h-crece">{notice}</span><button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => setNotice('')}>Cerrar</button></div>}
      <div className="con-ficha min-h-0 flex-1">
        <div className="h-rueda min-w-0">
          {rows.length === 0 ? (
            <div className="h-vacio"><b>{finished.length ? 'Nada pendiente' : 'No hay entregas'}</b><button type="button" className="h-btn" onClick={() => startNew('activity')}>Añadir entrega</button></div>
          ) : (
            <table className="h-tabla tabla-fija entregas">
              <colgroup><col /><col className="solo-ancho" style={{ width: 170 }} /><col className="solo-ancho" style={{ width: 90 }} /><col style={{ width: 168 }} /><col style={{ width: 128 }} /><col className="solo-ancho" style={{ width: 74 }} /><col style={{ width: 44 }} /></colgroup>
              <thead><tr><th>Entrega</th><th className="solo-ancho">Asignatura</th><th className="solo-ancho">Tipo</th><th>Fecha</th><th>Estado</th><th className="solo-ancho h-num">Nota</th><th /></tr></thead>
              <tbody>
                {rows.map((d) => {
                  const over = isDeliverableCompleted(d.status);
                  const late = !over && d.dueDate && d.dueDate < today;
                  return (
                    <tr key={d.id} ref={requestedItem === d.id ? setTarget : undefined} tabIndex={0} aria-selected={chosen?.id === d.id} {...hoardThing('deliverable', d.id, d.name)}
                      onClick={() => setChosenId(d.id)} onDoubleClick={() => setDraft(d)} onKeyDown={(e) => { if (e.key === 'Enter' && e.target === e.currentTarget) setDraft(d); }}>
                      <td className={over ? 'text-ink-500' : ''}><b>{d.name}</b></td>
                      <td className="solo-ancho text-ink-300">{names[d.subjectId]?.name}</td>
                      <td className="solo-ancho text-ink-300">{TYPE[d.type] ?? 'Otro'}</td>
                      <td>{d.dueDate ? <span className="dos"><span>{dayText(d.dueDate)}</span><span className={late ? 'text-rose-400' : daysTo(d.dueDate) <= 3 && !over ? 'text-rose-400' : 'text-ink-500'}>{over ? '' : late ? 'vencida' : d.dueTime && daysTo(d.dueDate) <= 1 ? d.dueTime : inDays(daysTo(d.dueDate))}</span></span> : <span className="text-ink-500">Sin fecha</span>}</td>
                      <td><select className="h-sel h-sel-s" aria-label={`Estado de ${d.name}`} value={d.status} onClick={(e) => e.stopPropagation()} onChange={(e) => void change(d.id, { status: e.target.value as DeliverableStatus })}>
                        {Object.entries(STATUS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></td>
                      <td className="solo-ancho h-num"><input className="nota" inputMode="decimal" aria-label={`Nota de ${d.name}`} placeholder="–" defaultValue={d.grade === undefined ? '' : fmt(d.grade)} key={d.grade ?? ''} onClick={(e) => e.stopPropagation()}
                        onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
                        onBlur={(e) => { const n = e.target.value.trim() === '' ? undefined : number(e.target.value); if (n !== d.grade) void change(d.id, { grade: n === undefined ? undefined : Math.max(0, Math.min(10, n)) }); }} /></td>
                      <td><MenuButton label={`Acciones de ${d.name}`} className="h-btn h-btn-0 h-btn-s h-btn-i" items={() => [{ label: 'Editar', hint: 'Intro', onSelect: () => setDraft(d) }, { label: 'Eliminar', danger: true, onSelect: () => void remove(d) }]} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          {finished.length > 0 && <button type="button" className="h-btn h-btn-0 m-2" onClick={() => setPast(!past)}>{past ? 'Ocultar lo terminado' : `Ver ${finished.length} ${finished.length === 1 ? 'terminada' : 'terminadas'}`}</button>}
        </div>
        <aside className="ficha debajo h-panel">
          {configs[cardSubject] && <Grade key={cardSubject} name={names[cardSubject]?.name ?? ''} config={configs[cardSubject]} deliverables={all.filter((d) => d.subjectId === cardSubject)}
            onSave={async (config) => { await gradingConfigRepo.save(config); setConfigs((prev) => ({ ...prev, [cardSubject]: config })); }} />}
          {hoard && <div className="border-t border-ink-700 px-3"><StudyCalendarPanel key={cardSubject} subjectId={cardSubject} subjectName={names[cardSubject]?.name ?? ''} /></div>}
        </aside>
      </div>
      <Modal open={!!draft} onClose={() => setDraft(null)} title={draft?.id ? 'Editar entrega' : draft?.type === 'exam' ? 'Añadir examen' : 'Añadir entrega'} size="sm">
        {draft && (
          <form onSubmit={(e) => { e.preventDefault(); void save(); }}>
            <label className="h-dato"><span>Nombre</span><input autoFocus className="h-campo" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></label>
            <label className="h-dato"><span>Asignatura</span><select className="h-sel" value={draft.subjectId} onChange={(e) => setDraft({ ...draft, subjectId: e.target.value })}>{subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
            <label className="h-dato"><span>Tipo</span><select className="h-sel" value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value as DeliverableType })}>{Object.entries(TYPE).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
            <label className="h-dato"><span>Fecha</span><input type="date" className="h-campo" value={draft.dueDate ?? ''} onChange={(e) => setDraft({ ...draft, dueDate: e.target.value })} /></label>
            <label className="h-dato"><span>Hora</span><input type="time" className="h-campo" value={draft.dueTime ?? ''} onChange={(e) => setDraft({ ...draft, dueTime: e.target.value })} /></label>
            {draft.type !== 'exam' && <label className="h-dato"><span>Puntos</span><input className="h-campo" inputMode="decimal" defaultValue={fmt(draft.continuousPoints ?? 0)} onChange={(e) => setDraft({ ...draft, continuousPoints: number(e.target.value) ?? 0 })} /></label>}
            <div className="h-pie"><button type="button" className="h-btn" onClick={() => setDraft(null)}>Cancelar</button><Button type="submit" disabled={!draft.name.trim()}>{draft.id ? 'Guardar' : 'Añadir'}</Button></div>
          </form>
        )}
      </Modal>
    </div>
  );
}

/** What the continuous work and the exam add up to, and what is still to be won. */
function Grade({ name, config, deliverables, onSave }: { name: string; config: SubjectGradingConfig; deliverables: Deliverable[]; onSave: (config: SubjectGradingConfig) => void }) {
  const bd = calcGradeBreakdown(config, deliverables.map((d) => ({ ...d, continuousPoints: d.continuousPoints || 0 })));
  const top = config.maxContinuousPoints * config.continuousWeight;
  const field = (label: string, value: number | undefined, set: (n: number | undefined) => SubjectGradingConfig, scale = 1) => (
    <label className="h-dato"><span>{label}</span><input className="h-campo" inputMode="decimal" key={value ?? ''} defaultValue={value === undefined ? '' : fmt(value * scale)}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
      onBlur={(e) => { const n = e.target.value.trim() === '' ? undefined : number(e.target.value); if (n !== value) onSave(set(n === undefined ? undefined : n / scale)); }} /></label>
  );
  return (
    <>
      <div className="h-panel-cab"><span className="h-crece truncate">Nota de {name}</span><span className="text-lg">{bd.finalGrade != null ? fmt(bd.finalGrade) : null}</span></div>
      <div className="px-3 pb-3">
        <div className="h-dato"><span>Continua</span><span className="medida"><span className="h-prog h-neutro" style={{ '--v': top ? Math.min(1, bd.continuousContribution / top) : 0 } as React.CSSProperties} />{fmt(bd.continuousContribution)} de {fmt(top)}</span></div>
        {bd.finalGrade == null && <div className="h-dato"><span>Queda por ganar</span><span>{fmt(bd.remainingPotential)}{bd.bestCaseGrade != null ? `, hasta un ${fmt(bd.bestCaseGrade)}` : ''}</span></div>}
        {field('Nota del examen', config.examGrade, (n) => ({ ...config, examGrade: n }))}
        <details className="mt-2"><summary className="cursor-pointer text-ink-300">Cómo se calcula</summary>
          {field('Peso continua %', config.continuousWeight, (n) => ({ ...config, continuousWeight: Math.max(0, Math.min(1, n ?? 0)) }), 100)}
          {field('Máximo continua', config.maxContinuousPoints, (n) => ({ ...config, maxContinuousPoints: n || 1 }))}
          {field('Puntos por test', config.testContinuousPoints, (n) => ({ ...config, testContinuousPoints: n ?? 0 }))}
        </details>
      </div>
    </>
  );
}
