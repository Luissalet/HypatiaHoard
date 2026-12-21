import { findSynced } from '@/data/findSynced';
import { PageHead } from '@/ui/components/PageHead';
import { Icon } from '@/ui/components/Icon';
import { familyCopy, useFamilyArrival } from '@/ui/components/FamilyAddress';
import { useEffect, useState, useCallback } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { db } from '@/data/db';
import { questionEvidence, type QuestionEvidence } from '@/data/hoardClient';
import { questionRepo, sessionRepo, keyConceptRepo } from '@/data/repos';
import { scoreAnswer } from '@/domain/scoring';
import { Button, Difficulty, Modal, Progress, TYPE_LABEL, TypeBadge } from '@/ui/components';
import type { Question, PracticeSession, UserAnswer, Topic, KeyConcept } from '@/domain/models';
import { v4 as uuidv4 } from 'uuid';
import { renderMd } from '@/utils/renderMd';
import { MdContent } from '@/ui/components/MdContent';
import { QuestionForm } from '@/ui/components/QuestionForm';
import { KeyConceptsSidebar } from '@/ui/components/KeyConceptsSidebar';


function PracticeSources({ question, session, onAppend }: {
  question: Question;
  session: PracticeSession;
  onAppend: (next: Question) => void;
}) {
  const navigate = useNavigate();
  const english = navigator.language.toLowerCase().startsWith('en');
  const [evidence, setEvidence] = useState<QuestionEvidence>();
  const [example, setExample] = useState<Question>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const unavailable = english ? 'The source could not be verified.' : 'No se pudo verificar el origen.';
  useEffect(() => {
    let active = true;
    void questionEvidence(question.id).then(async result => {
      if (!active) return;
      setEvidence(result);
      const ids = result.relatedQuestionIds.filter(id => !session.questionIds.includes(id));
      const candidates = await questionRepo.getManyByIds(ids);
      if (active) setExample(candidates.find(q => q.subjectId === question.subjectId));
    }).catch(() => { if (active) setNotice(unavailable); });
    return () => { active = false; };
  }, [question.id, question.subjectId, session.questionIds, unavailable]);

  const follow = async (uri?: string) => {
    setBusy(true);
    try {
      const latest = await questionEvidence(question.id);
      setEvidence(latest);
      if (uri) {
        for (const ref of latest.locations) {
          if (ref.status === 'verified' && ref.uri === uri) {
            navigate(`/open/source/${encodeURIComponent(ref.sourceId)}?chunk=${ref.chunkId}`);
            return;
          }
        }
      } else if (example && latest.relatedQuestionIds.includes(example.id)) {
        const appended = await db.transaction('rw', db.sessions, async () => {
          const current = await db.sessions.get(session.id);
          if (!current || current.finishedAt || current.questionIds.includes(example.id) ||
              JSON.stringify(current.questionIds) !== JSON.stringify(session.questionIds)) return false;
          await db.sessions.update(session.id, { questionIds: [...current.questionIds, example.id] });
          return true;
        });
        if (appended) {
          onAppend(example);
          setNotice(english ? 'Example added to this session.' : 'Ejemplo añadido al final de esta sesión.');
          return;
        }
        setNotice(english ? 'The session changed. Reopen it to continue.' : 'La sesión cambió. Vuelve a abrirla para continuar.');
      }
      setExample(undefined);
    } catch { setNotice(unavailable); }
    finally { setBusy(false); }
  };
  if (!evidence?.locations.length && !notice) return null;
  return (
    <aside className="space-y-2 rounded-xl border border-ink-700 bg-ink-900 p-4 text-sm" data-testid="practice-sources">
      <h3 className="font-semibold">{english ? 'Study material' : 'Material de estudio'}</h3>
      {evidence?.locations.map((ref, i) => ref.status === 'verified' ? (
        <button key={ref.uri} type="button" className="block text-left text-amber-400 underline break-all"
          disabled={busy} onClick={() => void follow(ref.uri)}>
          {english ? 'Open passage' : 'Abrir pasaje'} · {ref.filename}
          {ref.page != null ? ` · ${english ? 'p.' : 'pág.'} ${ref.page}` : ''}
        </button>
      ) : (
        <p key={i}>{ref.status === 'removed'
          ? (english ? 'The source was removed.' : 'Se ha retirado la fuente.')
          : (english ? 'The original passage no longer matches the index.' : 'El pasaje original ya no coincide con el índice.')}</p>
      ))}
      {example && !session.questionIds.includes(example.id) && (
        <button className="block text-amber-400 underline" type="button" disabled={busy} onClick={() => void follow()}>
          {english ? 'Add another example from this material' : 'Añadir otro ejemplo de este material'}
        </button>
      )}
      {notice && <p role="status">{notice}</p>}
    </aside>
  );
}

export function PracticeSessionPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const arrived = searchParams.has('arrived');
  const [target, setTarget] = useState<HTMLElement | null>(null);
  const announcement = useFamilyArrival(target, familyCopy().session);

  // D1: Exam mode
  const isExamMode = searchParams.get('examMode') === 'true';
  const examDurationMin = parseInt(searchParams.get('duration') ?? '60') || 60;

  const [session, setSession] = useState<PracticeSession | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [submitted, setSubmitted] = useState(false);
  const [answers, setAnswers] = useState<UserAnswer[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null);

  // Key concepts sidebar
  const [keyConcepts, setKeyConcepts] = useState<KeyConcept[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Per-question answer state
  const [selectedOptions, setSelectedOptions] = useState<string[]>([]);
  const [freeText, setFreeText] = useState('');
  const [blankAnswers, setBlankAnswers] = useState<Record<string, string>>({});
  const [focusedOptionIdx, setFocusedOptionIdx] = useState<number>(-1);

  useEffect(() => {
    if (!sessionId) return;
    (async () => {
      const s = await findSynced(() => sessionRepo.getById(sessionId));
      if (!s) { navigate('/'); return; }
      const qs = await questionRepo.getManyByIds(s.questionIds);
      // Keep original order
      const ordered = s.questionIds.map((id) => qs.find((q) => q.id === id)).filter(Boolean) as Question[];
      // Support multi-subject (global) sessions
      const subjectIds = s.subjectIds ?? [s.subjectId];
      const ts = await db.topics.where('subjectId').anyOf(subjectIds).toArray();
      const kcsArrays = await Promise.all(subjectIds.map((id) => keyConceptRepo.getBySubject(id)));
      const kcs = kcsArrays.flat();
      setSession(s);
      setQuestions(ordered);
      setTopics(ts);
      setKeyConcepts(kcs);
      // Resume: figure out where we left off
      const answeredIds = new Set(s.answers.map((a) => a.questionId));
      const nextIdx = ordered.findIndex((q) => !answeredIds.has(q.id));
      setAnswers(s.answers);
      setCurrentIndex(nextIdx === -1 ? ordered.length : nextIdx);
      setLoading(false);
    })();
  }, [sessionId]);

  // D1: Exam timer
  const [examTimeLeft, setExamTimeLeft] = useState(examDurationMin * 60); // seconds
  const [examTimedOut, setExamTimedOut] = useState(false);

  useEffect(() => {
    if (!isExamMode || loading || examTimedOut) return;
    const interval = setInterval(() => {
      setExamTimeLeft((prev) => {
        if (prev <= 1) {
          clearInterval(interval);
          setExamTimedOut(true);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(interval);
  }, [isExamMode, loading, examTimedOut]);

  // Auto-finish when exam times out
  useEffect(() => {
    if (examTimedOut && session) {
      sessionRepo.finish(session.id).then(() => {
        navigate(`/results/${session.id}`);
      });
    }
  }, [examTimedOut, session]);

  const currentQuestion = questions[currentIndex];
  const isFinished = currentIndex >= questions.length;
  const progress = questions.length === 0 ? 0 : currentIndex / questions.length;

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
  };

  const resetAnswerState = () => {
    setSelectedOptions([]);
    setFreeText('');
    setBlankAnswers({});
    setFocusedOptionIdx(-1);
    setSubmitted(false);
  };

  const handleToggleOption = (optId: string) => {
    if (submitted) return;
    setSelectedOptions((prev) =>
      prev.includes(optId) ? prev.filter((id) => id !== optId) : [...prev, optId]
    );
  };

  const handleSubmitAnswer = async () => {
    if (!currentQuestion || !session) return;

    const answer: UserAnswer = {
      questionId: currentQuestion.id,
      answeredAt: new Date().toISOString(),
    };

    if (currentQuestion.type === 'TEST') {
      answer.selectedOptionIds = selectedOptions;
    } else if (currentQuestion.type === 'DESARROLLO') {
      answer.freeText = freeText;
    } else if (currentQuestion.type === 'PRACTICO') {
      answer.freeText = freeText;
    } else if (currentQuestion.type === 'COMPLETAR') {
      answer.blankAnswers = blankAnswers;
    }

    const result = scoreAnswer(currentQuestion, answer);
    answer.result = result;

    // Save to session
    await sessionRepo.addAnswer(session.id, answer);

    // Update question stats (skip DESARROLLO until manual correction)
    if (result !== null) {
      await questionRepo.updateStats(currentQuestion.id, result);
    }

    const newAnswers = [...answers, answer];
    setAnswers(newAnswers);
    setSubmitted(true);
  };

  const handleNext = () => {
    resetAnswerState();
    setCurrentIndex((i) => i + 1);
  };

  const handlePrev = () => {
    if (currentIndex === 0) return;
    const prevIdx = currentIndex - 1;
    const prevAnswer = answers.find((a) => a.questionId === questions[prevIdx]?.id);
    if (prevAnswer) {
      resetAnswerState();
      setCurrentIndex(prevIdx);
      setSubmitted(true);
    }
  };

  const canGoPrev = currentIndex > 0 && !!answers.find((a) => a.questionId === questions[currentIndex - 1]?.id);

  const handleFinish = async () => {
    if (!session) return;
    await sessionRepo.finish(session.id);
    navigate(`/results/${session.id}`);
  };

  const handleEditSave = async (data: Omit<Question, 'id' | 'stats' | 'createdAt' | 'updatedAt' | 'contentHash'>) => {
    if (!editingQuestion) return;
    await questionRepo.update(editingQuestion.id, data);
    setQuestions((prev) =>
      prev.map((q) => q.id === editingQuestion.id ? { ...q, ...data } : q)
    );
    setEditingQuestion(null);
  };

  // ─── B1: Keyboard navigation ─────────────────────────────────────────────────
  const canSubmit =
    currentQuestion &&
    !submitted &&
    !(currentQuestion.type === 'TEST' && selectedOptions.length === 0) &&
    !(currentQuestion.type === 'COMPLETAR' && Object.keys(blankAnswers).length === 0);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Don't intercept when typing in inputs/textareas or when editing modal is open
      if ((e.target as HTMLElement).matches('input, textarea, select')) return;
      if (editingQuestion) return;
      if (isFinished) return;

      const opts = currentQuestion?.options ?? [];
      const isTestNotSubmitted = currentQuestion?.type === 'TEST' && !submitted && opts.length > 0;

      // ArrowUp / ArrowDown: navigate options for TEST questions
      if (isTestNotSubmitted && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
        e.preventDefault();
        setFocusedOptionIdx((prev) => {
          if (e.key === 'ArrowDown') return prev < opts.length - 1 ? prev + 1 : 0;
          return prev > 0 ? prev - 1 : opts.length - 1;
        });
        return;
      }

      // Space: toggle focused option (if one is focused), otherwise submit/next
      if (e.key === ' ') {
        e.preventDefault();
        if (isTestNotSubmitted && focusedOptionIdx >= 0 && focusedOptionIdx < opts.length) {
          handleToggleOption(opts[focusedOptionIdx].id);
        } else if (!submitted && canSubmit) {
          handleSubmitAnswer();
        } else if (submitted) {
          handleNext();
        }
        return;
      }

      // Enter: submit or next (always, regardless of focused option)
      if (e.key === 'Enter') {
        e.preventDefault();
        if (!submitted && canSubmit) {
          handleSubmitAnswer();
        } else if (submitted) {
          handleNext();
        }
        return;
      }

      // 1-4: toggle options for TEST questions
      if (['1', '2', '3', '4'].includes(e.key) && isTestNotSubmitted) {
        e.preventDefault();
        const idx = parseInt(e.key) - 1;
        if (idx < opts.length) {
          setFocusedOptionIdx(idx);
          handleToggleOption(opts[idx].id);
        }
        return;
      }

      // ArrowLeft / ArrowRight: navigate between already-answered questions
      if (e.key === 'ArrowLeft' && currentIndex > 0) {
        e.preventDefault();
        const prevIdx = currentIndex - 1;
        const prevAnswer = answers.find((a) => a.questionId === questions[prevIdx]?.id);
        if (prevAnswer) {
          setCurrentIndex(prevIdx);
          setSubmitted(true);
        }
        return;
      }
      if (e.key === 'ArrowRight' && submitted && currentIndex < questions.length - 1) {
        e.preventDefault();
        handleNext();
        return;
      }
    };

    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [submitted, canSubmit, currentIndex, currentQuestion, editingQuestion, isFinished, answers, questions, selectedOptions, blankAnswers, focusedOptionIdx]);

  if (loading) {
    return (
      <div className="flex items-center justify-center">
        <div className="text-ink-400 text-sm animate-pulse-soft">Cargando sesión...</div>
      </div>
    );
  }

  if (!session || questions.length === 0) {
    return (
      <div className="flex items-center justify-center text-ink-400">
        Sesión no encontrada
      </div>
    );
  }

  // Show finish screen
  if (isFinished) {
    const correct = answers.filter((a) => a.result === 'CORRECT').length;
    const wrong = answers.filter((a) => a.result === 'WRONG').length;
    const pending = answers.filter((a) => a.result === null).length;
    return (
      <div className="flex h-full flex-col">
        <PageHead title="Sesión terminada" />
        <div className="estudio">
          <div className="hoja">
            <p className="enunciado">{correct} de {questions.length} bien</p>
            <dl className="datos"><div><dt>Bien</dt><dd>{correct}</dd></div><div><dt>Mal</dt><dd>{wrong}</dd></div>{pending > 0 && <div><dt>Sin corregir</dt><dd>{pending}</dd></div>}</dl>
          </div>
          <div className="pie"><Button onClick={handleFinish}>Ver una a una</Button>
            <button type="button" className="h-btn" onClick={() => navigate(`/subject/${session.subjectId}`)}>Volver a la asignatura</button></div>
        </div>
      </div>
    );
  }

  const currentAnswer = answers.find((a) => a.questionId === currentQuestion.id);
  const autoResult = currentAnswer?.result;

  return (
    <div className="flex h-full flex-col">
      <PageHead headRef={arrived ? setTarget : undefined} tabIndex={arrived ? -1 : undefined}
        title={<>{arrived && <span className="sr-only" role="status">{announcement}</span>}{currentIndex + 1} de {questions.length}</>}>
        {isExamMode && <span className={`text-lg font-semibold ${examTimeLeft < 60 ? 'text-rose-400' : ''}`} role="timer">{formatTime(examTimeLeft)}</span>}
        {keyConcepts.length > 0 && <button type="button" className="h-btn" aria-pressed={sidebarOpen} onClick={() => setSidebarOpen((v) => !v)}>Conceptos ({keyConcepts.length})</button>}
        <button type="button" className="h-btn" onClick={() => { if (confirm('¿Salir de la sesión? Se queda guardada para seguir después.')) navigate(`/subject/${session.subjectId}`); }}>Salir</button>
      </PageHead>
      <Progress value={currentIndex} max={questions.length} color="amber" />

      <main className="estudio">
        <div className="datos-linea">
          <span className="h-crece truncate">{[TYPE_LABEL[currentQuestion.type], topics.find((t) => t.id === currentQuestion.topicId)?.title, ...(currentQuestion.tags ?? []).slice(0, 3)].filter(Boolean).join(', ')}</span>
          <Difficulty level={currentQuestion.difficulty} />
          <button type="button" className="h-btn h-btn-0 h-btn-s h-btn-i" aria-pressed={!!currentQuestion.starred} aria-label="Marcar como difícil" title="Marcar como difícil"
            onClick={async () => {
              const newStarred = !currentQuestion.starred;
              await questionRepo.update(currentQuestion.id, { starred: newStarred });
              setQuestions((prev) => prev.map((q) => q.id === currentQuestion.id ? { ...q, starred: newStarred } : q));
            }}><Icon n="star" fill={!!currentQuestion.starred} /></button>
          <button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => setEditingQuestion(currentQuestion)}>Editar</button>
        </div>
        <div className="hoja" data-look="content"><MdContent content={currentQuestion.prompt} className="prose enunciado" />
        {/* Imágenes del enunciado */} 
        {currentQuestion.imageDataUrls && currentQuestion.imageDataUrls.length > 0 && (
          <div className="flex flex-wrap gap-3">
            {currentQuestion.imageDataUrls.map((url, idx) => (
              <img
                key={idx}
                src={url}
                alt={`imagen ${idx + 1}`}
                className="max-h-72 object-contain cursor-pointer"
                onClick={() => window.open(url, '_blank')}
              />
            ))}
          </div>
        )}
        </div>

        {/* Answer area */}
        {!submitted ? (
          <AnswerInput
            question={currentQuestion}
            selectedOptions={selectedOptions}
            freeText={freeText}
            blankAnswers={blankAnswers}
            focusedOptionIdx={focusedOptionIdx}
            onToggleOption={handleToggleOption}
            onFreeTextChange={setFreeText}
            onBlankChange={(id, val) => setBlankAnswers((prev) => ({ ...prev, [id]: val }))}
          />
        ) : isExamMode ? (
          /* D1: In exam mode, don't show feedback — just a minimal confirmation */
          <p className="py-3 text-ink-500">Respuesta guardada</p>
        ) : (
          <AnswerResult
            question={currentQuestion}
            answer={currentAnswer!}
            result={autoResult}
            onNoteChange={async (note) => {
              await questionRepo.update(currentQuestion.id, { notes: note });
              setQuestions((prev) =>
                prev.map((q) => q.id === currentQuestion.id ? { ...q, notes: note } : q)
              );
            }}
            onManualResult={async (r) => {
              // For DESARROLLO: update answer result and question stats
              const updated = { ...currentAnswer!, manualResult: r, result: r };
              const newAnswers = answers.map((a) =>
                a.questionId === currentQuestion.id ? updated : a
              );
              setAnswers(newAnswers);
              // Update DB
              const session2 = await sessionRepo.getById(session.id);
              if (session2) {
                const updatedAnswers = session2.answers.map((a) =>
                  a.questionId === currentQuestion.id ? updated : a
                );
                await db.sessions.update(session.id, { answers: updatedAnswers });
                await questionRepo.updateStats(currentQuestion.id, r);
              }
            }}
          />
        )}

        {submitted && !isExamMode && !!currentQuestion.notebookSources?.length && (
          <PracticeSources key={currentQuestion.id} question={currentQuestion} session={session}
            onAppend={next => {
              setQuestions(previous => [...previous, next]);
              setSession({ ...session, questionIds: [...session.questionIds, next.id] });
            }} />
        )}

        <div className="pie">
          <button type="button" className="h-btn h-btn-i" aria-label="Pregunta anterior" title="Pregunta anterior" onClick={handlePrev} disabled={!canGoPrev}><Icon n="back" /></button>
          {!submitted ? (
            <Button onClick={handleSubmitAnswer} disabled={(currentQuestion.type === 'TEST' && selectedOptions.length === 0) || (currentQuestion.type === 'COMPLETAR' && Object.keys(blankAnswers).length === 0)}>
              Comprobar <kbd className="h-tecl">Intro</kbd></Button>
          ) : (
            <Button onClick={handleNext}>{currentIndex < questions.length - 1 ? 'Siguiente' : 'Terminar'} <kbd className="h-tecl">Intro</kbd></Button>
          )}
          {!submitted && (
            <button type="button" className="h-btn h-btn-0" onClick={() => {
              const answer: UserAnswer = { questionId: currentQuestion.id, answeredAt: new Date().toISOString(), result: 'WRONG' };
              void sessionRepo.addAnswer(session.id, answer);
              setAnswers((prev) => [...prev, answer]);
              setSubmitted(true);
            }}>No lo sé</button>
          )}
        </div>
      </main>

      {/* Modal edición de pregunta */}
      {editingQuestion && (
        <Modal open onClose={() => setEditingQuestion(null)} title="Editar pregunta">
          <QuestionForm
            subjectId={session.subjectId}
            topics={topics}
            initial={editingQuestion}
            onSave={handleEditSave}
            onCancel={() => setEditingQuestion(null)}
          />
        </Modal>
      )}

      {/* Sidebar de conceptos clave */}
      <KeyConceptsSidebar
        concepts={keyConcepts}
        topics={topics}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />
    </div>
  );
}

// ─── Answer Input Components ───────────────────────────────────────────────────

interface AnswerInputProps {
  question: Question;
  selectedOptions: string[];
  freeText: string;
  blankAnswers: Record<string, string>;
  focusedOptionIdx: number;
  onToggleOption: (id: string) => void;
  onFreeTextChange: (val: string) => void;
  onBlankChange: (id: string, val: string) => void;
}

function AnswerInput({
  question, selectedOptions, freeText, blankAnswers, focusedOptionIdx,
  onToggleOption, onFreeTextChange, onBlankChange,
}: AnswerInputProps) {
  if (question.type === 'TEST') {
    const isMulti = (question.correctOptionIds ?? []).length > 1;
    return (
      <div className="respuestas" role="group" aria-label="Opciones">
        {isMulti && <p className="mb-1 text-xs text-ink-500">Hay varias correctas</p>}
        {(question.options ?? []).map((opt, optIdx) => (
          <button key={opt.id} type="button" className="respuesta" aria-pressed={selectedOptions.includes(opt.id)} data-foco={focusedOptionIdx === optIdx || undefined} onClick={() => onToggleOption(opt.id)}>
            <kbd className="h-tecl">{optIdx + 1}</kbd>
            <span className="prose max-w-none" dangerouslySetInnerHTML={{ __html: renderMd(opt.text) }} />
          </button>
        ))}
      </div>
    );
  }

  if (question.type === 'COMPLETAR') {
    const blanks = question.blanks ?? [];
    // Render cloze text with input fields
    const parts = (question.clozeText ?? '').split(/\{\{[^}]+\}\}/);
    const blankMatches = [...((question.clozeText ?? '').matchAll(/\{\{([^}]+)\}\}/g))];

    return (
      <div className="flex flex-col gap-4">
        <div className="completar">
          {parts.map((part, i) => (
            <span key={i}>
              {part}
              {i < blankMatches.length && (
                <input
                  value={blankAnswers[blankMatches[i][1]] ?? ''}
                  onChange={(e) => onBlankChange(blankMatches[i][1], e.target.value)}
                  className="h-campo hueco-campo"
                  aria-label={`Hueco ${i + 1}`}
                  autoFocus={i === 0}
                />
              )}
            </span>
          ))}
        </div>
        {/* Fallback: show blank inputs if cloze text doesn't parse well */}
        {blanks.length > 0 && parts.length === 1 && (
          <div className="flex flex-col gap-2">
            {blanks.map((blank) => (
              <div key={blank.id} className="flex items-center gap-3">
                <span className="text-xs text-ink-500 w-20 flex-shrink-0">Hueco {blank.id}:</span>
                <input
                  value={blankAnswers[blank.id] ?? ''}
                  onChange={(e) => onBlankChange(blank.id, e.target.value)}
                  className="h-campo"
                />
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  // DESARROLLO / PRACTICO
  return (
    <div className="flex flex-col gap-2">
      <textarea
        value={freeText}
        onChange={(e) => onFreeTextChange(e.target.value)}
        rows={6}
        aria-label="Tu respuesta"
        placeholder={question.type === 'PRACTICO' ? 'Desarrollo y resultado' : 'Tu respuesta'}
        className="h-campo"
      />
      {question.type === 'PRACTICO' && question.numericAnswer && (
        <p className="text-xs text-ink-500">Pide un resultado numérico</p>
      )}
    </div>
  );
}

// ─── Answer Result ─────────────────────────────────────────────────────────────

interface AnswerResultProps {
  question: Question;
  answer: UserAnswer;
  result?: 'CORRECT' | 'WRONG' | null;
  onManualResult: (r: 'CORRECT' | 'WRONG') => void;
  onNoteChange?: (note: string) => void;
}

function AnswerResult({ question, answer, result, onManualResult, onNoteChange }: AnswerResultProps) {
  const [manualSet, setManualSet] = useState(false);
  const [editingNote, setEditingNote] = useState(false);
  const [noteText, setNoteText] = useState(question.notes ?? '');

  const isCorrect = result === 'CORRECT';
  const isWrong = result === 'WRONG';
  const isPending = result === null || result === undefined;

  return (
    <div className="resultado">
      {!isPending && <p className={`veredicto ${isCorrect ? 'text-sage-400' : 'text-rose-400'}`} role="status"><Icon n={isCorrect ? 'check' : 'x'} />{isCorrect ? 'Bien' : isWrong ? 'Mal' : ''}</p>}
      {question.type === 'TEST' && question.options && question.options.length > 0 ? (
        <div className="respuestas">
          {question.options.map((opt, i) => {
            const right = (question.correctOptionIds ?? []).includes(opt.id);
            const mine = (answer.selectedOptionIds ?? []).includes(opt.id);
            return (
              <div key={opt.id} className="respuesta" data-es={right ? 'bien' : mine ? 'mal' : undefined}>
                <span className="marca">{right ? <Icon n="check" size={14} /> : mine ? <Icon n="x" size={14} /> : <kbd className="h-tecl">{i + 1}</kbd>}</span>
                <span className="prose max-w-none h-crece" dangerouslySetInnerHTML={{ __html: renderMd(opt.text) }} />
                {mine && <span className="text-xs text-ink-500">tu respuesta</span>}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="comparar">
          <section><h3>Tu respuesta</h3><UserAnswerDisplay question={question} answer={answer} /></section>
          <section><h3>Respuesta</h3><CorrectAnswerDisplay question={question} />{question.type === 'PRACTICO' && question.numericAnswer && <p className="mt-2">Resultado: <b className="font-semibold">{question.numericAnswer}</b></p>}</section>
        </div>
      )}
      {(question.type === 'DESARROLLO' || question.type === 'PRACTICO') && isPending && !manualSet && (
        <div className="juicio"><span>¿Está bien?</span>
          <button type="button" className="h-btn" onClick={() => { onManualResult('CORRECT'); setManualSet(true); }}>Sí</button>
          <button type="button" className="h-btn" onClick={() => { onManualResult('WRONG'); setManualSet(true); }}>No</button></div>
      )}
      {question.explanation && <section><h3>Explicación</h3><MdContent content={question.explanation} className="prose" /></section>}
      {onNoteChange && (
        <section><h3>Nota</h3>
          {editingNote ? (
            <div className="flex flex-col gap-2">
              <textarea value={noteText} onChange={(e) => setNoteText(e.target.value)} rows={3} aria-label="Nota" className="h-campo" autoFocus />
              <div className="flex gap-2"><button type="button" className="h-btn h-btn-s" onClick={() => { onNoteChange(noteText); setEditingNote(false); }}>Guardar nota</button>
                <button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => { setEditingNote(false); setNoteText(question.notes ?? ''); }}>Cancelar</button></div>
            </div>
          ) : <button type="button" className="enlace whitespace-pre-wrap" onClick={() => setEditingNote(true)}>{question.notes || <span className="text-ink-500">Añadir nota</span>}</button>}
        </section>
      )}
    </div>
  );
}

function UserAnswerDisplay({ question, answer }: { question: Question; answer: UserAnswer }) {
  if (question.type === 'TEST') {
    const selected = answer.selectedOptionIds ?? [];
    if (selected.length === 0) return <p className="text-ink-500 text-sm italic">Sin respuesta</p>;
    return (
      <div className="flex flex-col gap-1">
        {(question.options ?? [])
          .filter((o) => selected.includes(o.id))
          .map((o) => (
            <div key={o.id} className="prose prose-invert prose-sm max-w-none" dangerouslySetInnerHTML={{ __html: renderMd(o.text) }} />
          ))}
      </div>
    );
  }
  if (question.type === 'COMPLETAR') {
    const blanks = answer.blankAnswers ?? {};
    return (
      <div className="flex flex-col gap-1">
        {Object.entries(blanks).map(([id, val]) => (
          <p key={id} className="text-sm text-ink-200">
            <span className="text-ink-500">{id}: </span>{val || <span className="italic text-ink-600">vacío</span>}
          </p>
        ))}
      </div>
    );
  }
  // DESARROLLO / PRACTICO
  return <p className="text-sm text-ink-200 whitespace-pre-wrap">{answer.freeText || <span className="italic text-ink-600">Sin respuesta</span>}</p>;
}

function CorrectAnswerDisplay({ question }: { question: Question }) {
  if (question.type === 'TEST') {
    const correctIds = new Set(question.correctOptionIds ?? []);
    return (
      <div className="flex flex-col gap-1">
        {(question.options ?? [])
          .filter((o) => correctIds.has(o.id))
          .map((o) => (
            <div key={o.id} className="prose prose-invert prose-sm max-w-none" dangerouslySetInnerHTML={{ __html: renderMd(o.text) }} />
          ))}
      </div>
    );
  }
  if (question.type === 'COMPLETAR') {
    return (
      <div className="flex flex-col gap-1">
        {(question.blanks ?? []).map((b) => (
          <p key={b.id} className="">
            <span className="text-ink-500">{b.id}: </span>{b.accepted.join(' / ')}
          </p>
        ))}
      </div>
    );
  }
  // DESARROLLO / PRACTICO
  return (
    <div>
      <div
        className="prose prose-invert prose-sm max-w-none"
        dangerouslySetInnerHTML={{ __html: renderMd(question.modelAnswer ?? 'Sin respuesta modelo') }}
      />
      {(question.keywords ?? []).length > 0 && <p className="mt-2 text-xs text-ink-300">Palabras clave: {question.keywords!.join(', ')}</p>}
    </div>
  );
}
