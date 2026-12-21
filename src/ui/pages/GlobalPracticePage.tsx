import { PageHead } from '@/ui/components/PageHead';
/**
 * GlobalPracticePage.tsx
 *
 * Página de configuración para práctica mixta cross-asignatura.
 * Permite seleccionar asignaturas, temas, tipos de pregunta y modo de sesión.
 */

import { useEffect, useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { db } from '@/data/db';
import { sessionRepo } from '@/data/repos';
import { Button, Input, EmptyState } from '@/ui/components';
import { Icon } from '@/ui/components/Icon';
import { questionBelongsToTopic } from '@/utils/questionUtils';
import type { Subject, Topic, Question, QuestionType } from '@/domain/models';

// ─── Constants ────────────────────────────────────────────────────────────────

const ALL_TYPES: { type: QuestionType; label: string }[] = [
  { type: 'TEST', label: 'Test' },
  { type: 'DESARROLLO', label: 'Desarrollo' },
  { type: 'COMPLETAR', label: 'Completar' },
  { type: 'PRACTICO', label: 'Práctico' },
];

type GlobalMode = 'random' | 'all' | 'failed' | 'smart';

// ─── Component ────────────────────────────────────────────────────────────────

export function GlobalPracticePage() {
  const navigate = useNavigate();

  // ── Data loading ──────────────────────────────────────────────────────────
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [topicsBySubject, setTopicsBySubject] = useState<Record<string, Topic[]>>({});
  const [questionsBySubject, setQuestionsBySubject] = useState<Record<string, Question[]>>({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      const [subs, allTopics, allQuestions] = await Promise.all([
        db.subjects.toArray(),
        db.topics.toArray(),
        db.questions.toArray(),
      ]);
      setSubjects(subs);

      const tByS: Record<string, Topic[]> = {};
      for (const t of allTopics) {
        (tByS[t.subjectId] ??= []).push(t);
      }
      // Sort topics by order within each subject
      for (const key of Object.keys(tByS)) {
        tByS[key].sort((a, b) => a.order - b.order);
      }
      setTopicsBySubject(tByS);

      const qByS: Record<string, Question[]> = {};
      for (const q of allQuestions) {
        (qByS[q.subjectId] ??= []).push(q);
      }
      setQuestionsBySubject(qByS);
      setLoading(false);
    })();
  }, []);

  // ── Selection state ───────────────────────────────────────────────────────
  const [selectedSubjectIds, setSelectedSubjectIds] = useState<Set<string>>(new Set());
  const [selectedTopicIds, setSelectedTopicIds] = useState<Set<string>>(new Set());
  const [expandedSubjects, setExpandedSubjects] = useState<Set<string>>(new Set());
  const [enabledTypes, setEnabledTypes] = useState<Set<QuestionType>>(new Set(['TEST', 'DESARROLLO', 'COMPLETAR', 'PRACTICO']));
  const [mode, setMode] = useState<GlobalMode>('smart');
  const [count, setCount] = useState('30');
  const [onlyUnseen, setOnlyUnseen] = useState(false);
  const [selectedDifficulties, setSelectedDifficulties] = useState<Set<number>>(new Set([1, 2, 3, 4, 5]));

  // Auto-select all subjects on first load
  useEffect(() => {
    if (subjects.length > 0 && selectedSubjectIds.size === 0) {
      setSelectedSubjectIds(new Set(subjects.map((s) => s.id)));
    }
  }, [subjects]);

  // ── Derived data ──────────────────────────────────────────────────────────

  const toggleSubject = (id: string) => {
    setSelectedSubjectIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
        // Also deselect all topics of this subject
        const subTopics = topicsBySubject[id] ?? [];
        setSelectedTopicIds((tp) => {
          const n = new Set(tp);
          for (const t of subTopics) n.delete(t.id);
          return n;
        });
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const toggleAllSubjects = () => {
    if (selectedSubjectIds.size === subjects.length) {
      setSelectedSubjectIds(new Set());
      setSelectedTopicIds(new Set());
    } else {
      setSelectedSubjectIds(new Set(subjects.map((s) => s.id)));
    }
  };

  const toggleExpandSubject = (id: string) => {
    setExpandedSubjects((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleTopic = (topicId: string) => {
    setSelectedTopicIds((prev) => {
      const next = new Set(prev);
      if (next.has(topicId)) next.delete(topicId);
      else next.add(topicId);
      return next;
    });
  };

  const toggleType = (t: QuestionType) => {
    setEnabledTypes((prev) => {
      const next = new Set(prev);
      if (next.has(t)) {
        if (next.size > 1) next.delete(t);
      } else {
        next.add(t);
      }
      return next;
    });
  };

  // Pool of questions matching all filters
  const filteredPool = useMemo(() => {
    let pool: Question[] = [];
    for (const subId of selectedSubjectIds) {
      const subQuestions = questionsBySubject[subId] ?? [];
      pool.push(...subQuestions);
    }

    // Filter by type
    pool = pool.filter((q) => enabledTypes.has(q.type));

    // Filter by topic selection (if any topics are selected, only include those)
    if (selectedTopicIds.size > 0) {
      pool = pool.filter((q) => {
        for (const tid of selectedTopicIds) {
          if (questionBelongsToTopic(q, tid)) return true;
        }
        return false;
      });
    }

    // Additional filters
    if (onlyUnseen) {
      pool = pool.filter((q) => q.stats.seen === 0);
    }
    if (selectedDifficulties.size < 5) {
      pool = pool.filter((q) => !q.difficulty || selectedDifficulties.has(q.difficulty));
    }

    return pool;
  }, [selectedSubjectIds, questionsBySubject, enabledTypes, selectedTopicIds, onlyUnseen, selectedDifficulties]);

  // Mode-specific counts
  const availableCount = useMemo(() => {
    if (mode === 'failed') return filteredPool.filter((q) => q.stats.lastResult === 'WRONG').length;
    if (mode === 'smart') {
      const today = new Date().toISOString().split('T')[0];
      const due = filteredPool.filter((q) => !q.stats.nextReviewAt || q.stats.nextReviewAt <= today).length;
      return due > 0 ? due : filteredPool.length; // fallback to all if none due
    }
    return filteredPool.length;
  }, [filteredPool, mode]);

  const failedCount = useMemo(() => filteredPool.filter((q) => q.stats.lastResult === 'WRONG').length, [filteredPool]);
  const smartCount = useMemo(() => {
    const today = new Date().toISOString().split('T')[0];
    return filteredPool.filter((q) => !q.stats.nextReviewAt || q.stats.nextReviewAt <= today).length;
  }, [filteredPool]);

  // Count by type across selected subjects
  const countByType = (type: QuestionType) => {
    let c = 0;
    for (const subId of selectedSubjectIds) {
      c += (questionsBySubject[subId] ?? []).filter((q) => q.type === type).length;
    }
    return c;
  };

  // ── Start session ─────────────────────────────────────────────────────────
  const handleStart = async () => {
    if (availableCount === 0) return;

    let pool = [...filteredPool];

    if (mode === 'all') {
      // Use all filtered questions as-is
    } else if (mode === 'failed') {
      pool = pool.filter((q) => q.stats.lastResult === 'WRONG');
    } else if (mode === 'smart') {
      const { sortByPriority } = await import('@/domain/spacedRepetition');
      const today = new Date().toISOString().split('T')[0];
      let due = pool.filter((q) => !q.stats.nextReviewAt || q.stats.nextReviewAt <= today);
      due = sortByPriority(due);
      if (due.length === 0) {
        pool = sortByPriority(pool).slice(0, 20);
      } else {
        pool = due;
      }
    } else {
      // random
      const n = Math.min(parseInt(count) || 30, pool.length);
      pool = [...pool].sort(() => Math.random() - 0.5).slice(0, n);
    }

    // Shuffle
    pool = pool.sort(() => Math.random() - 0.5);

    const subjectIdsArr = [...selectedSubjectIds];
    const session = await sessionRepo.create({
      subjectId: subjectIdsArr[0], // backward compat
      subjectIds: subjectIdsArr,
      mode: mode as any,
      questionIds: pool.map((q) => q.id),
    });

    navigate(`/practice/${session.id}`);
  };

  // ── Render ────────────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="flex items-center justify-center">
        <p className="text-ink-400 text-sm animate-pulse">Cargando…</p>
      </div>
    );
  }

  if (subjects.length < 2) {
    return (
      <div className="flex flex-col">
        <Header onBack={() => navigate('/')} />
        <div className="max-w-3xl p-3">
          <EmptyState
            title="Necesitas al menos 2 asignaturas"
            description="La práctica mixta junta preguntas de varias asignaturas."
          />
        </div>
      </div>
    );
  }

  const modes: [GlobalMode, string, number][] = [
    ['smart', 'Repaso de hoy', smartCount], ['random', 'Al azar', filteredPool.length], ['failed', 'Las que he fallado', failedCount], ['all', 'Todas', filteredPool.length],
  ];
  const starting = mode === 'random' ? Math.min(parseInt(count) || 30, availableCount) : mode === 'smart' && !smartCount ? Math.min(20, availableCount) : availableCount;

  return (
    <div className="flex flex-col">
      <Header onBack={() => navigate('/')} />
      <div className="practicar mixta">
        <div>
          <div className="flex items-center justify-between mb-1">
            <span className="text-xs text-ink-500">Asignaturas</span>
            <button type="button" className="h-btn h-btn-0 h-btn-s" onClick={toggleAllSubjects}>{selectedSubjectIds.size === subjects.length ? 'Ninguna' : 'Todas'}</button>
          </div>
          {subjects.map((s) => {
            const active = selectedSubjectIds.has(s.id);
            const topics = topicsBySubject[s.id] ?? [];
            const all = questionsBySubject[s.id] ?? [];
            const expanded = expandedSubjects.has(s.id);
            return (
              <div key={s.id}>
                <div className="flex items-center gap-1">
                  <label className="casilla flex-1 min-w-0">
                    <input type="checkbox" className="h-cas" checked={active} onChange={() => toggleSubject(s.id)} />
                    <i className="h-canal" data-look="data" style={{ background: s.color }} /><span className="h-crece truncate">{s.name}</span><small>{all.length}</small>
                  </label>
                  <button type="button" className="h-btn h-btn-0 h-btn-s h-btn-i" style={{ visibility: active && topics.length ? 'visible' : 'hidden' }} aria-expanded={expanded}
                    aria-label={`Temas de ${s.name}`} title="Elegir temas" onClick={() => toggleExpandSubject(s.id)}><Icon n={expanded ? 'down' : 'next'} size={14} /></button>
                </div>
                {active && expanded && topics.map((t) => (
                  <label key={t.id} className="casilla pl-6 pr-7">
                    <input type="checkbox" className="h-cas" checked={selectedTopicIds.has(t.id)} onChange={() => toggleTopic(t.id)} />
                    <span className="h-crece truncate">{t.title}</span><small>{all.filter((q) => questionBelongsToTopic(q, t.id)).length}</small>
                  </label>
                ))}
              </div>
            );
          })}
          {selectedTopicIds.size > 0 && <p className="text-xs text-ink-500 mt-2">Solo los temas marcados.</p>}
        </div>
        <div className="flex flex-col gap-4">
          <div className="modos" role="group" aria-label="Qué practicar">
            {modes.map(([id, label, n]) => (
              <button key={id} type="button" className="h-fila" aria-current={mode === id ? 'true' : undefined} aria-pressed={mode === id} onClick={() => setMode(id)}><span className="h-crece">{label}</span><small>{n}</small></button>
            ))}
          </div>
          {mode === 'random' && <Input label="Preguntas" type="number" min="1" max={filteredPool.length} value={count} onChange={(e) => setCount(e.target.value)} />}
          <div>
            <p className="text-xs text-ink-500 mb-1">Tipos</p>
            {ALL_TYPES.map(({ type, label }) => (
              <label key={type} className="casilla"><input type="checkbox" className="h-cas" checked={enabledTypes.has(type)} onChange={() => toggleType(type)} /><span className="h-crece">{label}</span><small>{countByType(type)}</small></label>
            ))}
          </div>
          <div>
            <p className="text-xs text-ink-500 mb-1">Dificultad</p>
            <div className="h-seg" role="group" aria-label="Dificultad">
              {[1, 2, 3, 4, 5].map((d) => (
                <button key={d} type="button" aria-pressed={selectedDifficulties.has(d)} onClick={() => setSelectedDifficulties((prev) => {
                  const next = new Set(prev);
                  if (!next.has(d)) next.add(d); else if (next.size > 1) next.delete(d);
                  return next;
                })}>{d}</button>
              ))}
            </div>
          </div>
          <label className="casilla"><input type="checkbox" className="h-cas" checked={onlyUnseen} onChange={(e) => setOnlyUnseen(e.target.checked)} /><span className="h-crece">Solo las que no he visto</span><small>{filteredPool.filter((q) => q.stats.seen === 0).length}</small></label>
          <div><Button onClick={handleStart} disabled={availableCount === 0 || selectedSubjectIds.size === 0}>Empezar, {starting} {starting === 1 ? 'pregunta' : 'preguntas'}</Button></div>
        </div>
      </div>
    </div>
  );
}

// ─── Header ─────────────────────────────────────────────────────────────────────

function Header({ onBack }: { onBack: () => void }) {
  return (
    <PageHead title="Práctica mixta" onBack={onBack} />
  );
}
