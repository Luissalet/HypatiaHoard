import { PageHead } from '@/ui/components/PageHead';
import { Icon } from '@/ui/components/Icon';
/**
 * Flashcard.tsx
 *
 * Modo repaso rápido: tarjetas con animación de flip.
 * No guarda sesión ni estadísticas — es solo para repasar visualmente.
 *
 * URL: /flashcard/:subjectId?topic=X&types=TEST,COMPLETAR&mode=random|all|topic|failed&count=20
 *
 * Teclado:
 *   Espacio / Enter  → voltear tarjeta
 *   →  / L           → siguiente
 *    / J           → anterior
 */

import { useEffect, useState, useCallback, useRef } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { useStore } from '@/ui/store';
import { questionRepo } from '@/data/repos';
import { Button, Difficulty, TYPE_LABEL } from '@/ui/components';
import { QuestionPreviewContent } from '@/ui/components/QuestionPreview';
import { renderMd } from '@/utils/renderMd';
import type { Question, QuestionType } from '@/domain/models';
import { MdContent } from '../components/MdContent';
import { PageCardView } from '../components/PageCardView';

type PageGrade = 'again' | 'hard' | 'good' | 'easy';

const PAGE_GRADES: { grade: PageGrade; label: string;  }[] = [
  { grade: 'again', label: 'Otra vez' },
  { grade: 'hard', label: 'Difícil' },
  { grade: 'good', label: 'Bien' },
  { grade: 'easy', label: 'Fácil' },
];

/** A page card is reviewed whole: the lesson is shown, then the user grades how much they recall. */
function PageFlashcard({ question, topicTitle, done, onGrade }: {
  question: Question; topicTitle: string; done: boolean; onGrade: (g: PageGrade) => void;
}) {
  return (
    <div className="contents" data-testid="page-flashcard">
      <div className="datos-linea">{['Página', topicTitle].filter(Boolean).join(', ')}</div>
      <div className="hoja" data-look="content"><h2 className="enunciado">{question.prompt}</h2><PageCardView html={question.pageHtml ?? ''} /></div>
      <div className="pie">
        {done ? <span className="text-ink-500">Calificada</span> : <><span className="text-ink-300">¿Cuánto recuerdas?</span>
          {PAGE_GRADES.map((g, i) => <button key={g.grade} type="button" className="h-btn" data-testid={`page-grade-${g.grade}`} onClick={() => onGrade(g.grade)}>{g.label} <kbd className="h-tecl">{i + 1}</kbd></button>)}</>}
      </div>
    </div>
  );
}


// ─── Single Flashcard ─────────────────────────────────────────────────────────

interface FlashcardProps {
  question: Question;
  topicTitle: string;
  flipped: boolean;
  onFlip: () => void;
  currentIndex: number;
  selfEvalDone: Set<number>;
  onSelfEval: (result: 'CORRECT' | 'WRONG') => void;
}

function Flashcard({ question, topicTitle, flipped, onFlip, currentIndex, selfEvalDone, onSelfEval }: FlashcardProps) {
  const done = selfEvalDone.has(currentIndex);
  return (
    <>
      <div className="datos-linea"><span className="h-crece truncate">{[TYPE_LABEL[question.type], topicTitle].filter(Boolean).join(', ')}</span><Difficulty level={question.difficulty} /></div>
      <div className="hoja ficha-estudio" data-look="content" role="button" tabIndex={0} onClick={onFlip} data-vuelta={flipped || undefined}
        onKeyDown={(e) => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); onFlip(); } }} aria-label={flipped ? 'Ver solo la pregunta' : 'Ver la respuesta'}>
        {flipped ? <QuestionPreviewContent key={question.id} question={question} explain={false} /> : (
          <div className="pregunta">
            <MdContent content={question.prompt} className="prose enunciado" />
            {(question.imageDataUrls ?? []).map((url, i) => <img key={i} src={url} alt={`Imagen ${i + 1}`} className="my-2 max-h-48 object-contain" />)}
            {question.type === 'TEST' && <ol className="opciones">{(question.options ?? []).map((opt, i) => <li key={opt.id}><span className="letra">{String.fromCharCode(97 + i)}</span><span className="prose" dangerouslySetInnerHTML={{ __html: renderMd(opt.text) }} /></li>)}</ol>}
            {question.type === 'COMPLETAR' && question.clozeText && <p>{question.clozeText.replace(/\{\{[^}]+\}\}/g, '________')}</p>}
          </div>
        )}
      </div>
      <div className="pie">
        {!flipped ? <Button onClick={onFlip}>Ver la respuesta <kbd className="h-tecl">Espacio</kbd></Button>
          : done ? <span className="text-ink-500">Calificada</span> : (
            <><button type="button" className="h-btn" onClick={() => onSelfEval('WRONG')}>No lo sabía <kbd className="h-tecl">1</kbd></button>
              <button type="button" className="h-btn" onClick={() => onSelfEval('CORRECT')}>Lo sabía <kbd className="h-tecl">2</kbd></button></>
          )}
      </div>
    </>
  );
}

// ─── Progress dots ────────────────────────────────────────────────────────────

function ProgressDots({ total, current, seen }: { total: number; current: number; seen: Set<number> }) {
  // Show at most 20 dots; otherwise show a simple bar
  if (total > 20) {
    const pct = Math.round(((current + 1) / total) * 100);
    return (
      <div className="flex items-center gap-3 text-xs text-ink-500">
        <div className="flex-1 h-1 bg-ink-800 rounded-full overflow-hidden">
          <div
            className="h-full bg-sage-600/60 rounded-full transition-all duration-300"
            style={{ width: `${pct}%` }}
          />
        </div>
        <span>{current + 1} / {total}</span>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-1.5 flex-wrap justify-center">
      {Array.from({ length: total }, (_, i) => (
        <div
          key={i}
          className={`rounded-full transition-all duration-200 ${
            i === current
              ? 'w-3 h-3 bg-sage-500'
              : seen.has(i)
              ? 'w-2 h-2 bg-ink-600'
              : 'w-2 h-2 bg-ink-800'
          }`}
        />
      ))}
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export function FlashcardPage() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { subjects, topics } = useStore();

  const [questions, setQuestions] = useState<Question[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [seenSet, setSeenSet] = useState<Set<number>>(new Set([0]));
  const [selfEvalDone, setSelfEvalDone] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [finished, setFinished] = useState(false);

  const subject = subjects.find((s) => s.id === subjectId);

  // ── Load questions ────────────────────────────────────────────────────────

  useEffect(() => {
    if (!subjectId) return;
    (async () => {
      setLoading(true);
      let pool = await questionRepo.getBySubject(subjectId);

      // Apply filters from query params
      const topicId = searchParams.get('topic');
      const typesParam = searchParams.get('types');
      const mode = searchParams.get('mode') ?? 'random';
      const count = parseInt(searchParams.get('count') ?? '20');

      const enabledTypes = typesParam
        ? new Set(typesParam.split(',') as QuestionType[])
        : new Set<QuestionType>(['TEST', 'DESARROLLO', 'COMPLETAR', 'PRACTICO']);

      pool = pool.filter((q) => enabledTypes.has(q.type));

      if (topicId) {
        pool = pool.filter((q) => q.topicId === topicId || q.topicIds?.includes(topicId));
      }

      if (mode === 'failed') {
        pool = pool.filter((q) => q.stats.lastResult === 'WRONG');
      }

      if (mode === 'smart') {
        const { sortByPriority } = await import('@/domain/spacedRepetition');
        pool = sortByPriority(pool);
      } else {
        // Shuffle
        pool = pool.sort(() => Math.random() - 0.5);
      }

      if (mode !== 'all' && mode !== 'smart') {
        pool = pool.slice(0, count);
      }

      setQuestions(pool);
      setCurrentIndex(0);
      setFlipped(false);
      setSeenSet(new Set([0]));
      setSelfEvalDone(new Set());
      setLoading(false);
    })();
  }, [subjectId, searchParams]);

  // ── Keyboard shortcuts ────────────────────────────────────────────────────

  const goNext = useCallback(() => {
    if (finished) return;
    setFlipped(false);
    setCurrentIndex((i) => {
      const next = i + 1;
      if (next >= questions.length) {
        setFinished(true);
        return i;
      }
      setSeenSet((prev) => new Set([...prev, next]));
      return next;
    });
  }, [questions.length, finished]);

  const goPrev = useCallback(() => {
    setFlipped(false);
    setCurrentIndex((i) => Math.max(0, i - 1));
  }, []);

  const handleFlip = useCallback(() => {
    setFlipped((f) => !f);
  }, []);

  const handleSelfEval = useCallback(async (result: 'CORRECT' | 'WRONG', grade?: PageGrade) => {
    const q = questions[currentIndex];
    if (!q) return;
    await questionRepo.updateStats(q.id, result, grade);
    setQuestions((prev) =>
      prev.map((question, i) =>
        i === currentIndex
          ? { ...question, stats: { ...question.stats, lastResult: result, seen: question.stats.seen + 1 } }
          : question
      )
    );
    setSelfEvalDone((prev) => new Set([...prev, currentIndex]));
    goNext();
  }, [questions, currentIndex, goNext]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Don't intercept if typing in an input
      if ((e.target as HTMLElement).matches('input, textarea')) return;

      if (questions[currentIndex]?.pageHtml) {
        // Page card: 1-4 grade the recall (again/hard/good/easy); the page itself has no flip.
        const idx = ['1', '2', '3', '4'].indexOf(e.key);
        if (idx >= 0 && !selfEvalDone.has(currentIndex)) {
          e.preventDefault();
          const grade = PAGE_GRADES[idx].grade;
          void handleSelfEval(grade === 'again' ? 'WRONG' : 'CORRECT', grade);
          return;
        }
        if (e.key === ' ') return;
      }

      if (e.key === '1' && flipped && !selfEvalDone.has(currentIndex)) {
        e.preventDefault();
        handleSelfEval('WRONG');
      } else if ((e.key === '2' || e.key === 'Enter') && flipped && !selfEvalDone.has(currentIndex)) {
        e.preventDefault();
        handleSelfEval('CORRECT');
      } else if (e.key === ' ') {
        e.preventDefault();
        handleFlip();
      } else if (e.key === 'ArrowRight' || e.key === 'l' || e.key === 'L') {
        e.preventDefault();
        goNext();
      } else if (e.key === 'ArrowLeft' || e.key === 'j' || e.key === 'J') {
        e.preventDefault();
        goPrev();
      }
    };

    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [handleFlip, handleSelfEval, goNext, goPrev, flipped, currentIndex, selfEvalDone, questions]);

  // ── Helpers ───────────────────────────────────────────────────────────────

  const currentQuestion = questions[currentIndex];
  const topicTitle = currentQuestion
    ? (topics.find((t) => t.id === currentQuestion.topicId)?.title ?? '')
    : '';

  // ── Loading ───────────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="flex items-center justify-center">
        <p className="text-ink-500 animate-pulse-soft">Preparando las tarjetas</p>
      </div>
    );
  }

  if (questions.length === 0) {
    return (
      <div className="h-vacio"><b>Ninguna tarjeta con esos filtros</b><button type="button" className="h-btn" onClick={() => navigate(`/subject/${subjectId}`)}>Volver</button></div>
    );
  }

  // ── Finished screen ───────────────────────────────────────────────────────

  if (finished) {
    return (
      <div className="flex h-full flex-col">
        <PageHead title={subject?.name ?? 'Tarjetas'} onBack={() => navigate(`/subject/${subjectId}`)} />
        <div className="estudio"><div className="hoja"><p className="enunciado">{questions.length} {questions.length === 1 ? 'tarjeta repasada' : 'tarjetas repasadas'}</p></div>
          <div className="pie">
            <Button onClick={() => {
              setQuestions((q) => [...q].sort(() => Math.random() - 0.5));
              setCurrentIndex(0); setFlipped(false); setSeenSet(new Set([0])); setSelfEvalDone(new Set()); setFinished(false);
            }}>Repetir en otro orden</Button>
            <button type="button" className="h-btn" onClick={() => navigate(`/subject/${subjectId}`)}>Volver a la asignatura</button></div></div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <PageHead title={`${currentIndex + 1} de ${questions.length}`} onBack={() => navigate(`/subject/${subjectId}`)}>
        <span className="solo-ancho text-ink-500">{subject?.name}</span>
        <button type="button" className="h-btn h-btn-i" aria-label="Anterior" title="Anterior" onClick={goPrev} disabled={currentIndex === 0}><Icon n="back" /></button>
        <button type="button" className="h-btn h-btn-i" aria-label="Siguiente" title="Siguiente" onClick={goNext}><Icon n="next" /></button>
      </PageHead>
      <div className="h-prog h-neutro" style={{ '--v': seenSet.size / questions.length } as React.CSSProperties} />
      <main className="estudio">
        {currentQuestion.pageHtml ? (
          <PageFlashcard key={currentIndex} question={currentQuestion} topicTitle={topicTitle} done={selfEvalDone.has(currentIndex)}
            onGrade={(g) => void handleSelfEval(g === 'again' ? 'WRONG' : 'CORRECT', g)} />
        ) : (
          <Flashcard key={currentIndex} question={currentQuestion} topicTitle={topicTitle} flipped={flipped} onFlip={handleFlip} currentIndex={currentIndex} selfEvalDone={selfEvalDone} onSelfEval={handleSelfEval} />
        )}
      </main>
    </div>
  );
}
