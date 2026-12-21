import { findSynced } from '@/data/findSynced';
import { PageHead } from '@/ui/components/PageHead';
import { Icon } from '@/ui/components/Icon';
import { familyCopy, hoardThing, useFamilyArrival } from '@/ui/components/FamilyAddress';
import { useEffect, useState, useMemo } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { sessionRepo, questionRepo } from '@/data/repos';
import { db } from '@/data/db';
import { Button, Modal, TYPE_LABEL } from '@/ui/components';
import { QuestionPreviewContent } from '@/ui/components/QuestionPreview';
import type { PracticeSession, Question, UserAnswer, Topic } from '@/domain/models';
import { QuestionForm } from '@/ui/components/QuestionForm';

export function ResultsPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const [params] = useSearchParams();
  const arrived = params.has('arrived');
  const [target, setTarget] = useState<HTMLHeadingElement | null>(null);
  const announcement = useFamilyArrival(target, familyCopy().session);
  const navigate = useNavigate();

  const [session, setSession] = useState<PracticeSession | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [selectedQ, setSelectedQ] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [answers, setAnswers] = useState<UserAnswer[]>([]);
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    (async () => {
      const s = await findSynced(() => sessionRepo.getById(sessionId));
      if (!s) { navigate('/'); return; }
      // Support multi-subject (global) sessions
      const subjectIds = s.subjectIds ?? [s.subjectId];
      const [qs, ts] = await Promise.all([
        questionRepo.getManyByIds(s.questionIds),
        db.topics.where('subjectId').anyOf(subjectIds).toArray(),
      ]);
      setSession(s);
      setQuestions(qs);
      setTopics(ts);
      setAnswers(s.answers);
      setLoading(false);
    })();
  }, [sessionId]);

  // All hooks MUST be called before any early return (Rules of Hooks)
  const correct = useMemo(() => answers.filter((a) => a.result === 'CORRECT').length, [answers]);
  const wrong = useMemo(() => answers.filter((a) => a.result === 'WRONG').length, [answers]);
  const pending = useMemo(() => answers.filter((a) => a.result === null || a.result === undefined).length, [answers]);
  const total = session?.questionIds.length ?? 0;
  const pct = useMemo(() => total === 0 ? 0 : Math.round((correct / total) * 100), [correct, total]);

  if (loading || !session) {
    return (
      <div className="flex items-center justify-center">
        <p className="text-ink-500 animate-pulse-soft">Cargando resultados...</p>
      </div>
    );
  }

  const handleRepeatFailed = async () => {
    const failedIds = answers
      .filter((a) => a.result === 'WRONG')
      .map((a) => a.questionId);
    if (failedIds.length === 0) return;
    const newSession = await sessionRepo.create({
      subjectId: session.subjectId, subjectIds: session.subjectIds,
      mode: 'failed',
      questionIds: failedIds,
    });
    navigate(`/practice/${newSession.id}`);
  };

  const handleRepeatExact = async () => {
    if (!session) return;
    const newSession = await sessionRepo.create({
      subjectId: session.subjectId, subjectIds: session.subjectIds,
      mode: session.mode,
      questionIds: [...session.questionIds],
    });
    navigate(`/practice/${newSession.id}`);
  };

  const chosen = questions.find((q) => q.id === (selectedQ ?? firstOpen(session.questionIds, answers)));
  const selectedAnswer = answers.find((a) => a.questionId === chosen?.id);

  const handleEditSave = async (data: Omit<Question, 'id' | 'stats' | 'createdAt' | 'updatedAt' | 'contentHash'>) => {
    if (!editingQuestion) return;
    await questionRepo.update(editingQuestion.id, data);
    setQuestions((prev) =>
      prev.map((q) => q.id === editingQuestion.id ? { ...q, ...data } : q)
    );
    setEditingQuestion(null);
  };

  const handleCorrectAnswer = async (result: 'CORRECT' | 'WRONG') => {
    if (!chosen || !sessionId) return;
    await sessionRepo.updateAnswer(sessionId, chosen.id, { manualResult: result, result });
    await questionRepo.updateStats(chosen.id, result);
    setAnswers((prev) =>
      prev.map((a) =>
        a.questionId === chosen.id ? { ...a, manualResult: result, result } : a
      )
    );
  };

  const back = () => navigate(session.subjectIds && session.subjectIds.length > 1 ? '/' : `/subject/${session.subjectId}`);
  const move = (e: React.KeyboardEvent, at: number) => {
    const next = e.key === 'ArrowDown' ? at + 1 : e.key === 'ArrowUp' ? at - 1 : -1;
    const id = session.questionIds[next];
    if (id) { e.preventDefault(); setSelectedQ(id); document.getElementById(`results-q-${id}`)?.focus(); }
  };

  return (
    <div className="con-ficha">
      <div className="flex flex-col min-h-0 overflow-auto">
        <PageHead title={`Sesión del ${new Date(session.createdAt).toLocaleDateString('es-ES', { day: 'numeric', month: 'long' })}`} onBack={back}>
          <Button variant={wrong > 0 ? 'secondary' : 'primary'} onClick={handleRepeatExact}>Repetir</Button>
          {wrong > 0 && <Button onClick={handleRepeatFailed}>Repetir falladas, {wrong}</Button>}
        </PageHead>
        <h1 ref={arrived ? setTarget : undefined} tabIndex={arrived ? -1 : undefined} className="sr-only">Resultados</h1>
        {arrived && <span className="sr-only" role="status">{announcement}</span>}
        <div className="resumen px-3 py-3">
          <div><b>{pct}%</b><span>de acierto</span></div>
          <div><b>{correct}</b><span>bien</span></div>
          <div><b>{wrong}</b><span>mal</span></div>
          {pending > 0 && <div><b>{pending}</b><span>por corregir</span></div>}
          {total > answers.length && <div><b>{total - answers.length}</b><span>sin contestar</span></div>}
        </div>
        <table className="h-tabla tabla-fija">
          <colgroup><col style={{ width: 34 }} /><col /><col className="solo-ancho" style={{ width: 170 }} /><col className="solo-ancho" style={{ width: 96 }} /></colgroup>
          <thead><tr><th /><th>Pregunta</th><th className="solo-ancho">Tema</th><th className="solo-ancho">Tipo</th></tr></thead>
          <tbody>
            {session.questionIds.map((id, at) => {
              const q = questions.find((x) => x.id === id);
              if (!q) return null;
              const result = answers.find((a) => a.questionId === id);
              return (
                <tr key={id} id={`results-q-${id}`} tabIndex={0} className="cursor-pointer" aria-selected={chosen?.id === id} onClick={() => setSelectedQ(id)} onKeyDown={(e) => move(e, at)}
                  {...hoardThing('question', q.id, q.prompt.slice(0, 120))}>
                  <td>{result?.result === 'CORRECT' ? <Icon n="check" className="text-sage-400" /> : result?.result === 'WRONG' ? <Icon n="x" className="text-rose-400" /> : result ? <span className="text-aviso" title="Por corregir">?</span> : null}</td>
                  <td>{q.prompt}</td>
                  <td className="solo-ancho text-ink-400">{topics.find((t) => t.id === q.topicId)?.title}</td>
                  <td className="solo-ancho text-ink-400">{TYPE_LABEL[q.type]}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {chosen && (
        <aside className="ficha encima h-panel" data-abierta={selectedQ ? '' : undefined}>
          <div className="h-herr"><button type="button" className="h-btn h-btn-0 h-btn-i solo-movil" aria-label="Volver a la lista" onClick={() => setSelectedQ(null)}><Icon n="back" /></button><span className="h-crece text-ink-400">{!selectedAnswer ? 'Sin contestar' : selectedAnswer.result === 'CORRECT' ? 'Bien' : selectedAnswer.result === 'WRONG' ? 'Mal' : 'Por corregir'}</span>
            <Button size="sm" variant="ghost" onClick={() => setEditingQuestion(chosen)}>Editar</Button></div>
          {selectedAnswer && selectedAnswer.result == null && (chosen.type === 'DESARROLLO' || chosen.type === 'PRACTICO') && (
            <div className="decidir pt-2"><p>Compara con el modelo. ¿Está bien?</p>
              <div className="flex gap-2"><Button size="sm" variant="secondary" onClick={() => handleCorrectAnswer('CORRECT')}>Bien</Button><Button size="sm" variant="secondary" onClick={() => handleCorrectAnswer('WRONG')}>Mal</Button></div></div>
          )}
          <div className="ficha-cuerpo">
            {selectedAnswer && <div className="cambio"><h3>Tu respuesta</h3><UserAnswerSummary question={chosen} answer={selectedAnswer} /></div>}
            <QuestionPreviewContent question={chosen} explain />
            {chosen.notes && <div className="cambio mt-3"><h3>Notas</h3><p className="whitespace-pre-wrap">{chosen.notes}</p></div>}
          </div>
        </aside>
      )}

      {/* Modal edición de pregunta */}
      {editingQuestion && session && (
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
    </div>
  );
}

function UserAnswerSummary({ question, answer }: { question: Question; answer: import('@/domain/models').UserAnswer }) {
  if (question.type === 'TEST') {
    const selected = answer.selectedOptionIds ?? [];
    if (!selected.length) return <p className="text-sm text-ink-600 italic">Sin respuesta</p>;
    const texts = (question.options ?? []).filter((o) => selected.includes(o.id)).map((o) => o.text);
    return <p className="text-sm text-ink-200">{texts.join(', ')}</p>;
  }
  if (question.type === 'COMPLETAR') {
    const entries = Object.entries(answer.blankAnswers ?? {});
    if (!entries.length) return <p className="text-sm text-ink-600 italic">Sin respuesta</p>;
    return (
      <div>
        {entries.map(([id, val]) => (
          <p key={id} className="text-sm text-ink-200"><span className="text-ink-500">{id}:</span> {val}</p>
        ))}
      </div>
    );
  }
  return <p className="text-sm text-ink-200 whitespace-pre-wrap">{answer.freeText || <span className="italic text-ink-600">Sin respuesta</span>}</p>;
}

/** What still needs the person comes first: a miss, then an answer to mark, then the first one. */
function firstOpen(ids: string[], answers: UserAnswer[]): string {
  const of = (id: string) => answers.find((a) => a.questionId === id);
  return ids.find((id) => of(id)?.result === 'WRONG') ?? ids.find((id) => of(id) && of(id)!.result == null) ?? ids[0];
}
