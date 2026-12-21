import { Icon } from '@/ui/components/Icon';
import { useState } from 'react';
import { MdContent } from '@/ui/components/MdContent';
import { renderMd } from '@/utils/renderMd';
import { generateExplanation } from '@/services/aiEngine';
import { questionRepo } from '@/data/repos';
import type { Question } from '@/domain/models';

// ── Cloze renderer (para preview) ──────────────────────────────────────────
export function renderClozePreview(clozeText: string, blanks: { id: string; accepted: string[] }[]): string {
  const blanksMap = Object.fromEntries(blanks.map((b) => [b.id, b.accepted[0] ?? b.id]));
  const filled = clozeText.replace(/\{\{([^}]+)\}\}/g, (_match, id) => {
    const answer = blanksMap[id] ?? id;
    return `\u27e6${answer}\u27e7`; // the Markdown escapes any HTML, so the gap is marked and dressed afterwards
  });
  return renderMd(filled).replace(/\u27e6([\s\S]*?)\u27e7/g, '<span class="hueco">$1</span>');
}

// ── Preview: enunciado + respuesta resuelta ─────────────────────────────────
export function QuestionPreviewContent({
  question,
  onExplanationGenerated,
  skip = [],
  explain: canExplain = true,
}: {
  question: Question;
  /** Fields shown elsewhere, with a change on them. */
  skip?: string[];
  /** Offers to write the explanation with a model when there is none. */
  explain?: boolean;
  onExplanationGenerated?: (explanation: string) => void;
}) {
  const correctIds = new Set(question.correctOptionIds ?? []);
  const [generatingExpl, setGeneratingExpl] = useState(false);
  const [explError, setExplError] = useState<string | null>(null);

  const explain = async () => {
    setGeneratingExpl(true);
    setExplError(null);
    try {
      const explanation = await generateExplanation(question);
      await questionRepo.update(question.id, { explanation });
      onExplanationGenerated?.(explanation);
    } catch (e) { setExplError(String(e)); } finally { setGeneratingExpl(false); }
  };
  const text = 'prose prose-invert max-w-none';

  return (
    <div className="pregunta" data-look="content">
      {!skip.includes('prompt') && <MdContent content={question.prompt} className={`${text} enunciado`} />}
      {(question.imageDataUrls ?? []).map((url, i) => <img key={i} src={url} alt={`Imagen ${i + 1}`} className="my-2 max-h-48 object-contain" />)}
      {question.type === 'TEST' && !skip.includes('options') && (
        <ol className="opciones">
          {(question.options ?? []).map((opt, i) => (
            <li key={opt.id} data-bien={correctIds.has(opt.id) || undefined}>
              <span className="letra">{correctIds.has(opt.id) ? <Icon n="check" size={14} /> : String.fromCharCode(97 + i)}</span>
              <span className={text} dangerouslySetInnerHTML={{ __html: renderMd(opt.text) }} />
            </li>
          ))}
        </ol>
      )}
      {question.type === 'COMPLETAR' && !skip.includes('clozeText') && (
        <>
          <div className={text} dangerouslySetInnerHTML={{ __html: renderClozePreview(question.clozeText ?? '', question.blanks ?? []) }} />
          {(question.blanks ?? []).some((b) => b.accepted.length > 1) && <p className="mt-2 text-xs text-ink-300">También vale: {(question.blanks ?? []).filter((b) => b.accepted.length > 1).map((b) => b.accepted.slice(1).join(' / ')).join('; ')}</p>}
        </>
      )}
      {(question.type === 'DESARROLLO' || question.type === 'PRACTICO') && !skip.includes('modelAnswer') && (
        <section><h3>Respuesta</h3>
          {question.modelAnswer ? <div className={text} dangerouslySetInnerHTML={{ __html: renderMd(question.modelAnswer) }} /> : <p className="text-ink-500">Sin respuesta modelo</p>}
          {question.numericAnswer && <p className="mt-2">Resultado: <b className="font-semibold">{question.numericAnswer}</b></p>}
          {(question.keywords ?? []).length > 0 && <p className="mt-2 text-xs text-ink-300">Palabras clave: {question.keywords!.join(', ')}</p>}
        </section>
      )}
      {!skip.includes('explanation') && (question.explanation || canExplain) && <section><h3>Explicación</h3>
        {question.explanation ? <div className={text} dangerouslySetInnerHTML={{ __html: renderMd(question.explanation) }} />
          : <button type="button" className="h-btn h-btn-s" disabled={generatingExpl} onClick={() => void explain()}>{generatingExpl ? 'Escribiendo' : 'Escribir con IA'}</button>}
        {explError && <p className="mt-1 text-xs text-rose-400" role="alert">{explError}</p>}
      </section>}
    </div>
  );
}
