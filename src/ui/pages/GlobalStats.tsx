import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { db } from '@/data/db';
import type { PracticeSession } from '@/domain/models';
import { useStore } from '@/ui/store';
import { AccuracyChart } from '@/ui/components/AccuracyChart';
import { PageHead } from '@/ui/components/PageHead';
import { useAppData } from '@/ui/shell/appData';

function calcStreak(sessions: PracticeSession[]): number {
  const days = new Set(sessions.filter(s => s.finishedAt).map(s => s.finishedAt!.split('T')[0]));
  let streak = 0;
  const d = new Date();
  while (days.has(d.toISOString().split('T')[0])) {
    streak++;
    d.setDate(d.getDate() - 1);
  }
  return streak;
}

export function GlobalStatsPage() {
  const navigate = useNavigate();
  const subjects = useStore((s) => s.subjects);
  const numbers = useAppData((s) => s.numbers);
  const [sessions, setSessions] = useState<PracticeSession[]>([]);
  useEffect(() => { void db.sessions.filter((s) => s.finishedAt != null).toArray().then(setSessions); }, []);
  const sum = (key: 'total' | 'unseen' | 'seen' | 'correct') => subjects.reduce((n, s) => n + (numbers[s.id]?.[key] ?? 0), 0);
  const [total, unseen, seen, correct] = [sum('total'), sum('unseen'), sum('seen'), sum('correct')];
  const streak = calcStreak(sessions);
  return (
    <div className="flex h-full flex-col">
      <PageHead title="Estadísticas" />
      <main className="columna">
        <section className="resumen">
          <div><b>{seen ? `${Math.round((100 * correct) / seen)} %` : '–'}</b><span>acierto</span></div>
          <div><b>{total - unseen} de {total}</b><span>preguntas vistas</span></div>
          <div><b>{sessions.length}</b><span>sesiones</span></div>
          <div><b>{streak}</b><span>{streak === 1 ? 'día seguido' : 'días seguidos'}</span></div>
        </section>
        <AccuracyChart sessions={sessions} />
        <section><h2>Por asignatura</h2>
          <table className="h-tabla tabla-fija asignaturas"><colgroup><col /><col style={{ width: 96 }} /><col className="solo-ancho" style={{ width: 100 }} /><col style={{ width: 160 }} /><col className="solo-ancho" style={{ width: 110 }} /></colgroup>
            <thead><tr><th>Asignatura</th><th className="h-num">Vistas</th><th className="h-num solo-ancho">Para hoy</th><th>Acierto</th><th className="solo-ancho" /></tr></thead>
            <tbody>{subjects.map((s) => {
              const n = numbers[s.id];
              const pct = n?.seen ? Math.round((100 * n.correct) / n.seen) : null;
              return (
                <tr key={s.id}><td><button type="button" className="enlace" onClick={() => navigate(`/subject/${s.id}/stats`)}><span className="nombre"><i className="h-canal" data-look="data" style={{ background: s.color }} /><b>{s.name}</b></span></button></td>
                  <td className="h-num text-ink-300">{(n?.total ?? 0) - (n?.unseen ?? 0)} de {n?.total ?? 0}</td><td className="h-num solo-ancho">{n?.due || ''}</td>
                  <td>{pct === null ? <span className="text-ink-500">Sin empezar</span> : <span className="medida"><span className="h-prog h-neutro" style={{ '--v': pct / 100 } as React.CSSProperties} />{pct} %</span>}</td>
                  <td className="solo-ancho"><button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => navigate(`/subject/${s.id}?tab=practice`)}>Practicar</button></td></tr>
              );
            })}</tbody></table></section>
      </main>
    </div>
  );
}
