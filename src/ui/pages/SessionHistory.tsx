import { PageHead } from '@/ui/components/PageHead';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { db } from '@/data/db';
import { subjectRepo } from '@/data/repos';
import { Button, EmptyState, Select } from '@/ui/components';
import type { Subject, PracticeSession, SessionMode } from '@/domain/models';

const MODE_LABELS: Record<string, string> = {
  random: 'Al azar',
  all: 'Todas',
  failed: 'Falladas',
  topic: 'Por tema',
  smart: 'Repaso',
  exam: 'Simulacro',
};

export function SessionHistoryPage() {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<PracticeSession[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterSubject, setFilterSubject] = useState('');
  const [filterMode, setFilterMode] = useState('');

  useEffect(() => {
    (async () => {
      const [allSessions, allSubjects] = await Promise.all([
        db.sessions
          .orderBy('createdAt')
          .reverse()
          .filter(s => s.finishedAt != null)
          .toArray(),
        subjectRepo.getAll(),
      ]);
      setSessions(allSessions);
      setSubjects(allSubjects);
      setLoading(false);
    })();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center">
        <p className="text-ink-500 animate-pulse">Cargando historial…</p>
      </div>
    );
  }

  const subjectMap = Object.fromEntries(subjects.map(s => [s.id, s]));

  const filtered = sessions.filter(s => {
    if (filterSubject) {
      const ids = s.subjectIds ?? [s.subjectId];
      if (!ids.includes(filterSubject)) return false;
    }
    if (filterMode && s.mode !== filterMode) return false;
    return true;
  });

  return (
    <div className="flex flex-col">
      <PageHead title={`${filtered.length} ${filtered.length === 1 ? 'sesión' : 'sesiones'}`}>
        <Select value={filterSubject} onChange={(e) => setFilterSubject(e.target.value)} aria-label="Asignatura">
          <option value="">Todas las asignaturas</option>
          {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Select value={filterMode} onChange={(e) => setFilterMode(e.target.value)} aria-label="Modo">
          <option value="">Todos los modos</option>
          {Object.entries(MODE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
      </PageHead>
      {filtered.length === 0 ? (
        <EmptyState title={filterSubject || filterMode ? 'Ninguna sesión con esos filtros' : 'Ninguna sesión terminada'}
          action={filterSubject || filterMode ? <Button variant="secondary" onClick={() => { setFilterSubject(''); setFilterMode(''); }}>Quitar filtros</Button> : undefined} />
      ) : (
        <table className="h-tabla tabla-fija sesiones">
          <colgroup><col style={{ width: 110 }} /><col /><col className="solo-ancho" style={{ width: 190 }} /><col style={{ width: 84 }} /><col style={{ width: 150 }} /><col className="solo-ancho" style={{ width: 84 }} /></colgroup>
          <thead><tr><th>Día</th><th>Asignatura</th><th className="solo-ancho">Modo</th><th className="h-num">Preguntas</th><th className="h-num">Acierto</th><th className="h-num solo-ancho">Duración</th></tr></thead>
          <tbody>
            {filtered.map((s) => {
              const total = s.questionIds.length;
              const pct = total === 0 ? 0 : Math.round((s.answers.filter((a) => a.result === 'CORRECT').length / total) * 100);
              const mixed = (s.subjectIds?.length ?? 0) > 1;
              const minutes = s.finishedAt ? Math.round((new Date(s.finishedAt).getTime() - new Date(s.createdAt).getTime()) / 60000) : null;
              const open = () => navigate(`/results/${s.id}`);
              return (
                <tr key={s.id} tabIndex={0} className="cursor-pointer" onClick={open} onKeyDown={(e) => { if (e.key === 'Enter') open(); }}>
                  <td className="text-ink-400">{new Date(s.createdAt).toLocaleDateString('es-ES', { weekday: 'short', day: 'numeric', month: 'short' }).replace(',', '')}</td>
                  <td><span className="nombre" title={mixed ? s.subjectIds!.map((id) => subjectMap[id]?.name).filter(Boolean).join(', ') : undefined}>
                    {(mixed ? s.subjectIds!.slice(0, 3) : [s.subjectId]).map((id) => <i key={id} className="h-canal" data-look="data" style={{ background: subjectMap[id]?.color }} />)}
                    <b>{mixed ? `${s.subjectIds!.length} asignaturas` : subjectMap[s.subjectId]?.name ?? 'Asignatura borrada'}</b></span></td>
                  <td className="solo-ancho text-ink-400">{MODE_LABELS[s.mode] ?? s.mode}</td>
                  <td className="h-num">{total}</td>
                  <td><span className="medida"><span className="h-prog h-neutro" style={{ '--v': pct / 100 } as React.CSSProperties} />{pct} %</span></td>
                  <td className="h-num solo-ancho text-ink-400">{minutes !== null && `${minutes} min`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}
