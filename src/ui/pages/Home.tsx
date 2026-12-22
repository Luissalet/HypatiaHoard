import { hoardThing } from '@/ui/components/FamilyAddress';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useStore } from '@/ui/store';
import { useHoardMode } from '@/data/hoardMode';
import { db } from '@/data/db';
import { loadSubjectExtraInfo } from '@/data/resourceLoader';
import { startSelection } from '@/data/startSelection';
import type { Subject, SubjectExtraInfo } from '@/domain/models';
import { Button } from '@/ui/components';
import { CalendarWidget } from '@/ui/components/CalendarWidget';
import { Icon } from '@/ui/components/Icon';
import { MenuAt, MenuButton, type MenuItem } from '@/ui/components/Menu';
import { NewSubject } from '@/ui/shell/NewSubject';
import { dayText, daysTo, dueQuestions, inDays, useAppData, type AgendaItem } from '@/ui/shell/appData';

type Order = 'name' | 'due' | 'unseen' | 'total' | 'right' | 'exam';
const right = (seen: number, correct: number) => (seen ? Math.round((100 * correct) / seen) : null);

export function HomePage() {
  const navigate = useNavigate();
  const hoard = useHoardMode();
  const { subjects, updateSubject, deleteSubject } = useStore();
  const { numbers, open, exams, agenda, proposals, loaded, refresh } = useAppData();
  const [chosen, setChosen] = useState<string>();
  const [order, setOrder] = useState<{ by: Order; down: boolean }>({ by: 'exam', down: false });
  const [creating, setCreating] = useState(false);
  const [starting, setStarting] = useState('');
  const [problem, setProblem] = useState('');
  const [extra, setExtra] = useState<Record<string, SubjectExtraInfo | null>>({});
  const [menu, setMenu] = useState<{ x: number; y: number; subject: Subject } | null>(null);

  useEffect(() => {
    void Promise.all(subjects.map(async (s) => [s.id, await loadSubjectExtraInfo(s.name)] as const)).then((all) => setExtra(Object.fromEntries(all)));
  }, [subjects]);

  const rows = useMemo(() => {
    const value = (s: Subject): string | number => {
      const n = numbers[s.id];
      switch (order.by) {
        case 'name': return s.name.toLocaleLowerCase('es');
        case 'exam': return exams[s.id] ?? '9999';
        case 'right': return right(n?.seen ?? 0, n?.correct ?? 0) ?? -1;
        default: return n?.[order.by] ?? 0;
      }
    };
    return [...subjects].sort((a, b) => {
      const x = value(a), y = value(b);
      const c = typeof x === 'string' ? x.localeCompare(String(y), 'es') : x - Number(y);
      return (order.down ? -c : c) || a.name.localeCompare(b.name, 'es');
    });
  }, [subjects, numbers, exams, order]);
  const subject = subjects.find((s) => s.id === chosen) ?? rows[0];
  const due = subjects.reduce((n, s) => n + (numbers[s.id]?.due ?? 0), 0);

  const review = async (ids: string[], key: string) => {
    setStarting(key); setProblem('');
    try {
      const questions = await dueQuestions(ids);
      if (questions.length) navigate(`/practice/${await startSelection(questions)}`);
    } catch (error) { setProblem(error instanceof Error ? error.message : String(error)); } finally { setStarting(''); }
  };
  const dropSession = async (id: string) => { await db.sessions.update(id, { finishedAt: new Date().toISOString() }); await refresh(); };
  const notesOf = (s: Subject) => (s.allowsNotes !== undefined ? s.allowsNotes : extra[s.id]?.allowsNotes);
  const setNotes = (s: Subject, allowsNotes: boolean | undefined) => void updateSubject(s.id, { allowsNotes });
  const actions = (s: Subject): MenuItem[] => [
    { label: 'Abrir', hint: 'Intro', onSelect: () => navigate(`/subject/${s.id}`) },
    { label: 'Practicar', onSelect: () => navigate(`/subject/${s.id}?tab=practice`) },
    { label: 'Tarjetas', onSelect: () => navigate(`/flashcard/${s.id}`) },
    ...(hoard ? [{ label: 'Repaso oral', onSelect: () => navigate(`/oral/${s.id}`) }, { label: 'Cuaderno', onSelect: () => navigate(`/subject/${s.id}/notebook`) }] : []),
    { label: 'Estadísticas', onSelect: () => navigate(`/subject/${s.id}/stats`) },
    { label: '', separator: true },
    { label: 'Eliminar', danger: true, onSelect: () => { if (confirm(`¿Eliminar «${s.name}» y todas sus preguntas?`)) void deleteSubject(s.id); } },
  ];

  const head = (by: Order, label: string, className = '') => (
    <th className={className} aria-sort={order.by === by ? (order.down ? 'descending' : 'ascending') : undefined}>
      <button type="button" onClick={() => setOrder({ by, down: order.by === by ? !order.down : by !== 'name' && by !== 'exam' && by !== 'right' })}>
        {label}{order.by === by ? (order.down ? ' ↓' : ' ↑') : ''}</button></th>
  );
  const move = (event: React.KeyboardEvent, at: number) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (event.key === 'Enter') navigate(`/subject/${rows[at].id}`);
    if (!step || !rows[at + step]) return;
    event.preventDefault();
    setChosen(rows[at + step].id);
    ((event.currentTarget as HTMLElement).parentElement?.children[at + step] as HTMLElement)?.focus();
  };

  return (
    <div className="con-ficha">
      <div className="flex min-h-0 min-w-0 flex-col">
        <div className="h-herr">
          <h1 className="h-crece truncate text-lg font-semibold">{due ? `${due} ${due === 1 ? 'pregunta' : 'preguntas'} para hoy` : 'Nada para hoy'}</h1>
          {subjects.length >= 2 && <button type="button" className="h-btn solo-ancho" onClick={() => navigate('/global-practice')}>Práctica mixta</button>}
          {hoard && subjects.length > 0 && <button type="button" className="h-btn" data-testid="dashboard-oral" onClick={() => navigate('/oral')}>Repaso oral</button>}
          <Button disabled={!due} loading={starting === 'all'} onClick={() => void review(subjects.map((s) => s.id), 'all')}>Repasar</Button>
        </div>
        {problem && <div className="h-aviso" role="alert"><span className="h-crece">No se ha podido abrir el repaso. {problem}</span></div>}
        {proposals.map((p) => (
          <div key={p.uri} className="h-aviso"><span className="h-crece">{p.pending} {p.pending === 1 ? 'cambio propuesto' : 'cambios propuestos'} en {p.title}</span>
            <button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => navigate(p.uri)}>Ver</button></div>
        ))}
        <div className="h-rueda">
          {!loaded ? null : subjects.length === 0 ? (
            <div className="h-vacio"><b>No hay asignaturas</b>
              <div className="flex flex-wrap gap-2"><Button onClick={() => setCreating(true)}>Nueva asignatura</Button>
                <button type="button" className="h-btn" onClick={() => navigate('/marketplace')}>Instalar del Marketplace</button></div></div>
          ) : (
            <table className="h-tabla tabla-fija asignaturas">
              <colgroup><col /><col style={{ width: 84 }} /><col className="solo-ancho" style={{ width: 84 }} /><col className="solo-ancho" style={{ width: 96 }} /><col className="solo-ancho" style={{ width: 150 }} /><col style={{ width: 156 }} /><col style={{ width: 44 }} /></colgroup>
              <thead><tr>{head('name', 'Asignatura')}{head('due', 'Para hoy', 'h-num')}{head('unseen', 'Sin ver', 'h-num solo-ancho')}{head('total', 'Preguntas', 'h-num solo-ancho')}{head('right', 'Acierto', 'solo-ancho')}{head('exam', 'Examen')}<th /></tr></thead>
              <tbody>
                {rows.map((s, at) => {
                  const n = numbers[s.id];
                  const pct = right(n?.seen ?? 0, n?.correct ?? 0);
                  const when = exams[s.id];
                  return (
                    <tr key={s.id} tabIndex={0} aria-selected={subject?.id === s.id} onKeyDown={(e) => move(e, at)} {...hoardThing('subject', s.id, s.name)}
                      onClick={() => (matchMedia('(max-width:760px)').matches ? navigate(`/subject/${s.id}`) : setChosen(s.id))} onDoubleClick={() => navigate(`/subject/${s.id}`)}
                      onContextMenu={(e) => { e.preventDefault(); setChosen(s.id); setMenu({ x: e.clientX, y: e.clientY, subject: s }); }}>
                      <td><span className="nombre"><i className="h-canal" data-look="data" style={{ background: s.color }} /><b>{s.name}</b></span></td>
                      <td className="h-num">{n?.due || ''}</td>
                      <td className="h-num solo-ancho text-ink-300">{n?.unseen || ''}</td>
                      <td className="h-num solo-ancho text-ink-300">{n?.total ?? 0}</td>
                      <td className="solo-ancho">{pct === null ? <span className="text-ink-500">Sin empezar</span> : <span className="medida"><span className="h-prog h-neutro" style={{ '--v': pct / 100 } as React.CSSProperties} />{pct} %</span>}</td>
                      <td>{when ? <span className="dos"><span>{dayText(when)}</span><span className={daysTo(when) <= 7 ? 'text-rose-400' : 'text-ink-500'}>{inDays(daysTo(when))}</span></span> : null}</td>
                      <td><MenuButton label={`Acciones de ${s.name}`} items={() => actions(s)} className="h-btn h-btn-0 h-btn-s h-btn-i" /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          {open.length > 0 && (
            <section className="tramo"><h2>Sin terminar</h2>
              {open.map((s) => {
                const names = (s.subjectIds?.length ? s.subjectIds : [s.subjectId]).map((id) => subjects.find((x) => x.id === id)?.name).filter(Boolean).join(', ');
                return (
                  <div key={s.id} className="linea"><span className="h-crece truncate">{names}</span>
                    <span className="text-ink-500">{s.answers.length} de {s.questionIds.length}</span>
                    <button type="button" className="h-btn h-btn-s" onClick={() => navigate(`/practice/${s.id}`)}>Seguir</button>
                    <button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => void dropSession(s.id)}>Cerrar sesión</button></div>
                );
              })}
            </section>
          )}
          <Coming agenda={agenda} onOpen={(item) => { const at = item.url?.split('#')[1]; navigate(at ?? '/deliverables'); }} />
        </div>
      </div>

      <aside className="ficha h-panel">
        {subject && <SubjectCard key={subject.id} subject={subject} exam={exams[subject.id]} info={extra[subject.id]} notes={notesOf(subject)} onNotes={(v) => setNotes(subject, v)}
          reviewing={starting === subject.id} onReview={() => void review([subject.id], subject.id)} />}
        <div className="mt-auto border-t border-ink-700 p-3"><CalendarWidget subjects={subjects} /></div>
      </aside>
      {menu && <MenuAt x={menu.x} y={menu.y} label={`Acciones de ${menu.subject.name}`} items={actions(menu.subject)} onClose={() => setMenu(null)} />}
      <NewSubject open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}

function Coming({ agenda, onOpen }: { agenda: AgendaItem[]; onOpen: (item: AgendaItem) => void }) {
  if (!agenda.length) return null;
  const days = [...new Set(agenda.map((i) => i.start.slice(0, 10)))];
  return (
    <section className="tramo"><h2>Próximos días</h2>
      {days.map((day) => agenda.filter((i) => i.start.slice(0, 10) === day).map((item, at) => (
        <button key={item.id} type="button" className="linea pulsable" onClick={() => onOpen(item)}>
          <span className="dia">{at === 0 ? dayText(day) : ''}</span>
          <span className={`h-crece truncate ${item.kind === 'exam' ? 'font-medium' : 'text-ink-300'}`}>{item.title}</span>
          <span className="text-ink-500">{item.start.length > 10 ? item.start.slice(11, 16) : ''}</span>
        </button>
      )))}
    </section>
  );
}

function SubjectCard({ subject, exam, info, notes, onNotes, reviewing, onReview }: {
  subject: Subject; exam?: string; info?: SubjectExtraInfo | null; notes?: boolean; onNotes: (value: boolean | undefined) => void; reviewing: boolean; onReview: () => void;
}) {
  const navigate = useNavigate();
  const hoard = useHoardMode();
  const n = useAppData((s) => s.numbers[subject.id]);
  if (!n) return null;
  return (
    <>
      <div className="h-panel-cab"><span className="h-crece truncate">{subject.name}</span></div>
      <div className="px-3 pb-3">
        <div className="mb-2 flex flex-wrap gap-1.5">
          <button type="button" className="h-btn" onClick={() => navigate(`/subject/${subject.id}`)}>Abrir</button>
          <Button variant="secondary" disabled={!n.due} loading={reviewing} onClick={onReview}>Repasar {n.due || ''}</Button>
          {hoard && <button type="button" className="h-btn" onClick={() => navigate(`/subject/${subject.id}/notebook`)}>Cuaderno</button>}
        </div>
        <div className="h-dato"><span>Examen</span>{exam ? <span>{dayText(exam)}, {inDays(daysTo(exam))}</span> : <button type="button" className="text-left underline" onClick={() => navigate(`/subject/${subject.id}?tab=plan`)}>Poner fecha</button>}</div>
        <div className="h-dato"><span>Apuntes</span>
          <select className="h-sel" aria-label="Apuntes en el examen" value={notes === undefined ? '' : notes ? 'si' : 'no'} onChange={(e) => onNotes(e.target.value === '' ? undefined : e.target.value === 'si')}>
            <option value="">Sin indicar</option><option value="si">Se permiten</option><option value="no">No se permiten</option></select></div>
        {info?.professor && <div className="h-dato"><span>Profesorado</span><span className="truncate">{info.professor}</span></div>}
        {n.toGrade > 0 && <div className="h-dato"><span>Sin corregir</span><button type="button" className="text-left underline" onClick={() => navigate('/sessions')}>{n.toGrade} {n.toGrade === 1 ? 'respuesta' : 'respuestas'}</button></div>}
        {n.topics.length > 0 && (
          <div className="mt-3">
            <div className="mb-1 flex text-xs text-ink-500"><span className="h-crece">Tema</span><span>Acierto</span></div>
            {n.topics.map((t) => {
              const pct = right(t.seen, t.correct);
              return (
                <button key={t.id} type="button" className="tema" onClick={() => navigate(`/subject/${subject.id}?tab=questions&topic=${t.id}`)}>
                  <span className="h-crece truncate">{t.title}</span>
                  {pct === null ? <span className="text-ink-500">sin ver</span> : <><span className="h-prog h-neutro" style={{ '--v': pct / 100 } as React.CSSProperties} /><span className="pct">{pct} %</span></>}
                </button>
              );
            })}
          </div>
        )}
        {(info?.externalLinks?.length ?? 0) > 0 && (
          <div className="mt-3">{info!.externalLinks!.map((link) => <a key={link.url} className="tema" href={link.url} target="_blank" rel="noopener noreferrer"><span className="h-crece truncate">{link.name}</span><Icon n="out" size={13} /></a>)}</div>
        )}
      </div>
    </>
  );
}
