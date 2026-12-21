/**
 * StudyPlanPanel.tsx
 *
 * "Plan" tab of a subject (local Hoard app): every day until the exam with its reviews,
 * new cards, timed mock exams and final review, computed by the server from the bank and
 * the review schedule. Buttons start today's session or a timed mock weighted to the
 * weak topics; the settings are saved per subject (the family agenda shows the days).
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, EmptyState, Input } from '@/ui/components';
import { HoardError } from '@/data/hoardClient';
import { clearStudyPlan, getStudyPlan, mockExamIds, type PlanDay, type StudyPlan } from '@/data/planClient';
import { localIdsFor, serverIdFor } from '@/data/hoardSync';
import { db } from '@/data/db';

const WEEK = [
  { id: 0, short: 'L', name: 'lunes' },
  { id: 1, short: 'M', name: 'martes' },
  { id: 2, short: 'X', name: 'miércoles' },
  { id: 3, short: 'J', name: 'jueves' },
  { id: 4, short: 'V', name: 'viernes' },
  { id: 5, short: 'S', name: 'sábado' },
  { id: 6, short: 'D', name: 'domingo' },
];

const KIND_LABEL: Record<PlanDay['kind'], string> = {
  study: 'Estudio',
  mock: 'Simulacro',
  final: 'Repaso final',
  rest: 'Descanso',
  exam: 'Examen',
};

interface Props {
  subjectId: string;
  /** The subject's exam date known to this device, if any (fills the form). */
  examDate?: string;
}

function formatDay(iso: string): string {
  return new Date(`${iso}T12:00:00`).toLocaleDateString('es-ES', { day: 'numeric', month: 'short' });
}

export function StudyPlanPanel({ subjectId, examDate }: Props) {
  const navigate = useNavigate();
  const serverSubjectId = serverIdFor('subject', subjectId);
  const [plan, setPlan] = useState<StudyPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<'save' | 'today' | 'mock' | 'clear' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [date, setDate] = useState(examDate ?? '');
  const [minutes, setMinutes] = useState('60');
  const [rest, setRest] = useState<number[]>([]);
  const [mockN, setMockN] = useState('20');
  const [mockMin, setMockMin] = useState('30');
  const [showAll, setShowAll] = useState(false);

  const fill = useCallback((p: StudyPlan) => {
    setPlan(p);
    setDate(p.settings.examDate);
    setMinutes(String(p.settings.minutesPerDay));
    setRest(p.settings.restDays);
    setMockN(String(p.settings.mockQuestions));
    setMockMin(String(p.settings.mockMinutes));
  }, []);

  // First look: the saved plan, else the exam date the server or this device knows (preview, not saved).
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getStudyPlan({ subject: serverSubjectId })
      .catch((e) => {
        if (examDate && e instanceof HoardError && e.status === 400) {
          return getStudyPlan({ subject: serverSubjectId, exam_date: examDate });
        }
        throw e;
      })
      .then((p) => { if (!cancelled) fill(p); })
      .catch((e) => {
        if (cancelled) return;
        setPlan(null);
        const msg = e instanceof Error ? e.message : String(e);
        if (!/fecha del examen/i.test(msg)) setError(msg);
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [serverSubjectId, examDate, fill]);

  const save = async () => {
    setBusy('save');
    setError(null);
    try {
      fill(await getStudyPlan({
        subject: serverSubjectId,
        exam_date: date || undefined,
        minutes_per_day: Number(minutes) || 60,
        rest_days: rest,
        mock_questions: Number(mockN) || 20,
        mock_minutes: Number(mockMin) || undefined,
        save: true,
      }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const forget = async () => {
    if (!confirm('¿Olvidar el plan de esta asignatura? Tus tarjetas y tu progreso no cambian.')) return;
    setBusy('clear');
    try {
      await clearStudyPlan(serverSubjectId);
      setPlan((p) => (p ? { ...p, saved: false } : p));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  /** Local ids of server question ids that exist in this browser. */
  const toLocal = async (serverIds: string[]): Promise<string[]> => {
    const out: string[] = [];
    for (const sid of serverIds) {
      for (const id of localIdsFor('question', sid)) {
        if (await db.questions.get(id)) { out.push(id); break; }
      }
    }
    return out;
  };

  const startToday = async () => {
    if (!plan) return;
    setBusy('today');
    setError(null);
    try {
      const ids = await toLocal(plan.todayPlan.questionIds);
      if (ids.length === 0) {
        setError('Hoy no hay tarjetas que repasar ni nuevas: el plan está al día.');
        return;
      }
      const { sessionRepo } = await import('@/data/repos');
      const session = await sessionRepo.create({ subjectId, mode: 'smart', questionIds: ids });
      navigate(`/practice/${session.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const startMock = async () => {
    if (!plan) return;
    setBusy('mock');
    setError(null);
    try {
      const ids = await toLocal(await mockExamIds(serverSubjectId, plan.settings.mockQuestions));
      if (ids.length === 0) {
        setError('No hay preguntas para el simulacro.');
        return;
      }
      const { sessionRepo } = await import('@/data/repos');
      const session = await sessionRepo.create({ subjectId, mode: 'exam', questionIds: ids });
      navigate(`/practice/${session.id}?examMode=true&duration=${plan.settings.mockMinutes}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const today = plan?.days.find((d) => d.date === plan.today) ?? null;
  const visibleDays = useMemo(() => {
    if (!plan) return [];
    const rest = plan.days.filter((d) => d.date !== plan.today);
    return showAll ? rest : rest.slice(0, 14);
  }, [plan, showAll]);

  return (
    <div className="plan-estudio" data-testid="study-plan">
      <div className="min-w-0">
        {error && <p className="h-aviso" role="alert">{error}</p>}
        {loading && <p className="p-3 text-ink-500">Calculando…</p>}
        {!loading && !plan && !error && <EmptyState title="Sin fecha de examen" description="Con la fecha se reparten los repasos, lo que falta por ver y los simulacros." />}
        {plan && (
          <>
            <div className="resumen px-3 pt-4 pb-3">
              <div><b>{plan.daysLeft}</b><span>días, {plan.studyDays} de estudio</span></div>
              <div><b>{plan.totals.seenPct}%</b><span>visto, faltan {plan.totals.unseen}</span></div>
              <div><b>{plan.totals.dueNow}</b><span>para repasar hoy</span></div>
              <div><b>{plan.totals.mocks}</b><span>simulacros</span></div>
              <div><b>{plan.totals.peakMinutes}</b><span>min el día más cargado</span></div>
            </div>
            {plan.warnings.map((w, i) => <p key={i} className="h-aviso">{w}</p>)}
            {plan.weakTopics.length > 0 && (
              <p className="px-3 pb-3 text-ink-400">
                Flojo en {plan.weakTopics.map((w) => `${w.topic}${w.accuracy !== null ? ` (${Math.round(w.accuracy * 100)}%)` : ''}`).join(', ')}
              </p>
            )}
            {today && (
              <section className="hoy" data-testid="plan-today">
                <h2>Hoy, {KIND_LABEL[today.kind].toLowerCase()}{today.minutes > 0 ? `, ${today.minutes} min` : ''}</h2>
                <ul>{today.tasks.map((t, i) => <li key={i}>{t}</li>)}</ul>
                <div className="flex flex-wrap gap-2">
                  {today.kind !== 'rest' && today.kind !== 'exam' && (
                    <Button onClick={() => void startToday()} loading={busy === 'today'} disabled={plan.todayPlan.questionIds.length === 0}
                      variant={today.kind === 'mock' ? 'secondary' : 'primary'}>
                      Empezar, {plan.todayPlan.questionIds.length} preguntas
                    </Button>
                  )}
                  <Button variant={today.kind === 'mock' ? 'primary' : 'secondary'} onClick={() => void startMock()}
                    loading={busy === 'mock'} disabled={plan.totals.questions === 0}>
                    Simulacro, {plan.settings.mockQuestions} en {plan.settings.mockMinutes} min
                  </Button>
                </div>
              </section>
            )}
            <table className="h-tabla dias" aria-label="Próximos días">
              <tbody>
                {visibleDays.map((d) => (
                  <tr key={d.date} className={d.kind === 'rest' ? 'text-ink-500' : ''}>
                    <td>{d.weekday.slice(0, 3)} {formatDay(d.date)}</td>
                    <td className={d.kind === 'exam' ? 'text-aviso' : ''}>{KIND_LABEL[d.kind]}</td>
                    <td className="h-num">{d.minutes > 0 && <span className={d.overload ? 'text-aviso' : ''} title={d.overload ? 'Más de lo que tienes al día' : undefined}>{d.minutes} min</span>}</td>
                    <td className="tareas" title={d.tasks.join(' ')}>{d.kind !== 'rest' && d.tasks.join(' ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {plan.days.length - 1 > 14 && (
              <button type="button" onClick={() => setShowAll((v) => !v)} className="h-btn h-btn-0 m-2">
                {showAll ? 'Solo dos semanas' : `Los ${plan.days.length - 1} días`}
              </button>
            )}
          </>
        )}
      </div>
      <form className="ajustes" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <Input label="Fecha del examen" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        <Input label="Minutos al día" type="number" min={10} max={600} step={5} value={minutes} onChange={(e) => setMinutes(e.target.value)} />
        <Input label="Preguntas por simulacro" type="number" min={5} max={100} value={mockN} onChange={(e) => setMockN(e.target.value)} />
        <Input label="Minutos por simulacro" type="number" min={5} max={300} value={mockMin} onChange={(e) => setMockMin(e.target.value)} />
        <fieldset>
          <legend className="text-xs text-ink-500 mb-1">Descanso</legend>
          <div className="h-seg">
            {WEEK.map((w) => {
              const on = rest.includes(w.id);
              return (
                <button key={w.id} type="button" aria-pressed={on} aria-label={w.name} title={on ? `El ${w.name} no se estudia` : `Descansar el ${w.name}`}
                  onClick={() => setRest((r) => (on ? r.filter((x) => x !== w.id) : [...r, w.id].sort()))}>{w.short}</button>
              );
            })}
          </div>
        </fieldset>
        <div className="flex gap-2">
          <Button type="submit" variant={plan ? 'secondary' : 'primary'} loading={busy === 'save'} disabled={!date}>{plan?.saved ? 'Actualizar' : 'Guardar'}</Button>
          {plan?.saved && <Button type="button" variant="ghost" onClick={() => void forget()} loading={busy === 'clear'}>Olvidar</Button>}
        </div>
        {!plan?.saved && plan && <p className="text-ink-500 text-xs">Sin guardar no sale en la agenda.</p>}
      </form>
    </div>
  );
}
