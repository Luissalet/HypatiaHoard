import { AccuracyChart } from '@/ui/components/AccuracyChart';
import { dayText, localDay } from '@/ui/shell/appData';
import { findSynced } from '@/data/findSynced';
import { PageHead } from '@/ui/components/PageHead';
import { useEffect, useState, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { db, getSettings, saveSettings } from '@/data/db';
import { subjectRepo, questionRepo } from '@/data/repos';
import { Button } from '@/ui/components';
import { LeitnerBoxes } from '@/ui/components/LeitnerBoxes';
import { generateStudyGuide, downloadMarkdown } from '@/data/exportStudyGuide';
import type { Subject, Topic, Question, PracticeSession } from '@/domain/models';

const MODE: Record<string, string> = { random: 'Al azar', all: 'Todas', failed: 'Falladas', topic: 'Por tema', smart: 'Repaso', exam: 'Examen' };

export function StatsPage() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const navigate = useNavigate();

  const [subject, setSubject] = useState<Subject | null>(null);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [sessions, setSessions] = useState<PracticeSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [goal, setGoal] = useState<number>(0);

  useEffect(() => {
    if (!subjectId) return;
    (async () => {
      const s = await findSynced(() => subjectRepo.getById(subjectId));
      if (!s) {
        navigate('/');
        return;
      }
      const ts = await db.topics.where('subjectId').equals(subjectId).toArray();
      const qs = await questionRepo.getBySubject(subjectId);
      const allSessions = await db.sessions.where('subjectId').equals(subjectId).toArray();
      const finished = allSessions
        .filter((s) => s.finishedAt)
        .sort((a, b) => (b.finishedAt! > a.finishedAt! ? 1 : -1))
        .slice(0, 20);
      setSubject(s);
      setTopics(ts);
      setQuestions(qs);
      setSessions(finished);
      setLoading(false);
    })();
  }, [subjectId]);

  useEffect(() => {
    if (!subjectId) return;
    getSettings().then(s => setGoal(s.subjectGoals?.[subjectId] ?? 0));
  }, [subjectId]);

  const globalStats = useMemo(() => {
    return {
      total: questions.length,
      seen: questions.filter((q) => q.stats.seen > 0).length,
      unseen: questions.filter((q) => q.stats.seen === 0).length,
      correct: questions.reduce((acc, q) => acc + q.stats.correct, 0),
      wrong: questions.reduce((acc, q) => acc + q.stats.wrong, 0),
      totalAttempts: questions.reduce((acc, q) => acc + q.stats.seen, 0),
    };
  }, [questions]);

  const correctPct = useMemo(() => {
    return globalStats.totalAttempts === 0 ? 0 : Math.round((globalStats.correct / globalStats.totalAttempts) * 100);
  }, [globalStats]);

  const topicStats = useMemo(() => {
    const today = new Date().toISOString().split('T')[0];
    return topics
      .map((topic) => {
        const topicQuestions = questions.filter((q) => q.topicId === topic.id || (q.topicIds && q.topicIds.includes(topic.id)));
        const seen = topicQuestions.filter((q) => q.stats.seen > 0).length;
        const correct = topicQuestions.reduce((acc, q) => acc + q.stats.correct, 0);
        const totalAttempts = topicQuestions.reduce((acc, q) => acc + q.stats.seen, 0);
        const correctPct = totalAttempts === 0 ? 0 : Math.round((correct / totalAttempts) * 100);
        const overdue = topicQuestions.filter(
          (q) => q.stats.nextReviewAt && q.stats.nextReviewAt <= today
        ).length;
        return { topic, count: topicQuestions.length, seen, correctPct, overdue };
      })
      .sort((a, b) => b.count - a.count);
  }, [topics, questions]);

  const problematicQuestions = useMemo(() => {
    const today = new Date().toISOString().split('T')[0];
    return questions
      .filter((q) => q.stats.seen > 0)
      .map((q) => {
        const failRate = q.stats.seen === 0 ? 0 : Math.round(((q.stats.seen - q.stats.correct) / q.stats.seen) * 100);
        const isOverdue = q.stats.nextReviewAt && q.stats.nextReviewAt <= today;
        return { question: q, failRate, isOverdue };
      })
      .sort((a, b) => b.failRate - a.failRate)
      .slice(0, 10);
  }, [questions]);

  if (loading) {
    return (
      <div className="flex items-center justify-center">
        <p className="text-ink-500 animate-pulse">Cargando estadísticas…</p>
      </div>
    );
  }

  if (!subject) {
    return (
      <div className="flex items-center justify-center">
        <div className="text-ink-500 text-center">
          <p className="font-display text-xl mb-4">Asignatura no encontrada</p>
          <Button onClick={() => navigate('/')}>Ir a Hoy</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="text-ink-100 flex flex-col">
      {/* Header */}
      <PageHead title={`Estadísticas de ${subject.name}`} onBack={() => navigate(`/subject/${subjectId}`)}>
        <button type="button" className="h-btn" onClick={async () => {
          const md = await generateStudyGuide(subjectId!);
          if (!md) return;
          downloadMarkdown(md, `Resumen_${subject.name.replace(/\s+/g, '_')}_${new Date().toISOString().split('T')[0]}.md`);
        }}>Exportar resumen</button>
      </PageHead>

      <main className="columna">
        <section className="resumen">
          <div><b>{globalStats.totalAttempts ? `${correctPct} %` : '–'}</b><span>acierto</span></div>
          <div><b>{globalStats.seen} de {globalStats.total}</b><span>preguntas vistas</span></div>
          <div><b>{globalStats.totalAttempts}</b><span>respuestas</span></div>
          <label className="objetivo"><span>Objetivo {goal || 80} %{globalStats.totalAttempts ? (correctPct >= (goal || 80) ? ', conseguido' : `, faltan ${(goal || 80) - correctPct}`) : ''}</span>
            <input type="range" className="h-des" min="50" max="100" step="5" value={goal || 80} aria-label="Objetivo de acierto" onChange={async (e) => {
              const v = parseInt(e.target.value);
              setGoal(v);
              const saved = await getSettings();
              await saveSettings({ subjectGoals: { ...(saved.subjectGoals ?? {}), [subjectId!]: v } });
            }} /></label>
        </section>
        <AccuracyChart sessions={sessions} />
        {questions.length > 0 && <section><h2>Dónde está cada pregunta</h2><LeitnerBoxes subjectId={subjectId!} questions={questions} /></section>}
        {topicStats.length > 0 && (
          <section><h2>Por tema</h2>
            <table className="h-tabla tabla-fija"><colgroup><col /><col style={{ width: 96 }} /><col className="solo-ancho" style={{ width: 96 }} /><col style={{ width: 160 }} /><col className="solo-ancho" style={{ width: 110 }} /></colgroup>
              <thead><tr><th>Tema</th><th className="h-num">Vistas</th><th className="h-num solo-ancho">Para hoy</th><th>Acierto</th><th className="solo-ancho" /></tr></thead>
              <tbody>{topicStats.map(({ topic, count, seen, correctPct: pct, overdue }) => (
                <tr key={topic.id}><td>{topic.title}</td><td className="h-num text-ink-300">{seen} de {count}</td><td className="h-num solo-ancho">{overdue || ''}</td>
                  <td>{seen ? <span className="medida"><span className="h-prog h-neutro" data-tone={seen >= 3 && pct < 50 ? 'rose' : undefined} style={{ '--v': pct / 100 } as React.CSSProperties} />{pct} %</span> : <span className="text-ink-500">Sin ver</span>}</td>
                  <td className="solo-ancho"><button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => navigate(`/subject/${subjectId}?tab=practice&topic=${topic.id}`)}>Practicar</button></td></tr>
              ))}</tbody></table></section>
        )}
        {problematicQuestions.some((x) => x.failRate > 0) && (
          <section><h2>Las que más fallas</h2>
            <table className="h-tabla tabla-fija"><colgroup><col /><col className="solo-ancho" style={{ width: 200 }} /><col style={{ width: 90 }} /></colgroup>
              <thead><tr><th>Pregunta</th><th className="solo-ancho">Tema</th><th className="h-num">Fallos</th></tr></thead>
              <tbody>{problematicQuestions.filter((x) => x.failRate > 0).map(({ question, failRate }) => (
                <tr key={question.id}><td><button type="button" className="enlace" onClick={() => navigate(`/subject/${subjectId}?tab=questions&question=${question.id}`)}>{question.prompt}</button></td>
                  <td className="solo-ancho text-ink-300">{topics.find((t) => t.id === question.topicId)?.title}</td><td className="h-num">{failRate} %</td></tr>
              ))}</tbody></table></section>
        )}
        {sessions.length > 0 && (
          <section><h2>Últimas sesiones</h2>
            <table className="h-tabla tabla-fija"><colgroup><col style={{ width: 130 }} /><col /><col style={{ width: 110 }} /><col style={{ width: 90 }} /></colgroup>
              <thead><tr><th>Fecha</th><th>Modo</th><th className="h-num">Bien</th><th className="h-num">Acierto</th></tr></thead>
              <tbody>{sessions.map((x) => {
                const good = x.answers.filter((a) => a.result === 'CORRECT').length;
                return (
                  <tr key={x.id}><td><button type="button" className="enlace" onClick={() => navigate(`/results/${x.id}`)}>{dayText(localDay(new Date(x.finishedAt!)))}</button></td>
                    <td className="text-ink-300">{MODE[x.mode] ?? x.mode}</td><td className="h-num">{good} de {x.questionIds.length}</td><td className="h-num">{x.questionIds.length ? Math.round((100 * good) / x.questionIds.length) : 0} %</td></tr>
                );
              })}</tbody></table></section>
        )}
      </main>
    </div>
  );
}
