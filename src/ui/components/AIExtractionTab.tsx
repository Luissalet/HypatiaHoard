/**
 * AIExtractionTab.tsx
 *
 * Pestaña "IA" en SubjectView. Permite subir archivos y extraer/generar
 * preguntas usando un modelo de IA (OpenAI o Anthropic).
 */

import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Button, Progress, Select } from './index';
import { AISettingsPanel } from './AISettingsPanel';
import { AIReviewModal, type AcceptedQuestion } from './AIReviewModal';
import {
  getActiveProvider,
  getEffectiveAISettings,
  extractFileContent,
  type ExtractedQuestion,
  type ExtractionMode,
} from '@/services/aiEngine';
import { generateSubjectGuide } from '@/services/generateSubjectGuide';
import { downloadContributionGuide } from '@/data/generateContributionGuide';
import { slugify } from '@/domain/normalize';
import type { Topic, Question, Subject } from '@/domain/models';
import { useStore } from '@/ui/store';
import { listStoredPdfs, getPdfBlobUrl } from '@/data/pdfStorage';
import { extractPdfText } from '@/utils/pdfTextExtractor';
import { loadPdfMapping, getPdfUrl } from '@/data/resourceLoader';
import { loadCategoryFromDB } from '@/data/resourceFromDB';

// ─── Props ───────────────────────────────────────────────────────────────────

interface AIExtractionTabProps {
  subject: Subject;
  topics: Topic[];
}

// ─── Accepted file extensions ────────────────────────────────────────────────

const ACCEPT = '.pdf,.docx,.txt,.md,.markdown,.jpg,.jpeg,.png,.webp';

// ─── Prompt templates for external LLM ──────────────────────────────────────

const PROMPT_GENERATE = `[Adjunta aquí tus apuntes/resúmenes/PDFs del tema como contexto]

Usando ese contexto, crea [N] preguntas para la asignatura "[NOMBRE ASIGNATURA]", tema "[NOMBRE TEMA]", siguiendo estrictamente las normas del documento adjunto GUIA_CONTRIBUTION_PACKS.md.

Slugs obligatorios (del Anexo de la guía — no inventar):
  subjectKey: "[SLUG ASIGNATURA]"
  topicKey:   "[SLUG TEMA]"

Devuelve únicamente el JSON válido del contribution pack, sin texto adicional.`.trim();

const PROMPT_EXTRACT = `[Adjunta aquí el examen, test o extracto con las preguntas]

Extrae todas las preguntas de ese documento y genera un contribution pack según las especificaciones exactas de GUIA_CONTRIBUTION_PACKS.md (adjunta también). Para cada pregunta:
- Determina su tipo: TEST, DESARROLLO, COMPLETAR o PRACTICO
- Determina su tema de origen consultando el Anexo de la guía
- Si el documento no incluye respuestas, resuélvelas basándote en el contexto del temario
- Asigna dificultad (1–5) y origin: "examen_anterior" | "test" | "clase" | "alumno"

Slugs obligatorios (del Anexo de la guía — no inventar):
  subjectKey: "[SLUG ASIGNATURA]"

Devuelve únicamente el JSON válido del contribution pack, sin texto adicional.`.trim();

// ─── Component ───────────────────────────────────────────────────────────────

export function AIExtractionTab({ subject, topics }: AIExtractionTabProps) {
  const { createQuestion, loadQuestions } = useStore();

  // State
  const [mode, setMode] = useState<ExtractionMode>('extract');
  const [file, setFile] = useState<File | null>(null);
  const [inputMode, setInputMode] = useState<'file' | 'text'>('file');
  const [freeText, setFreeText] = useState('');
  const [selectedTopicId, setSelectedTopicId] = useState<string>(topics[0]?.id ?? '');
  const [maxQuestions, setMaxQuestions] = useState(20);
  const [extracting, setExtracting] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressLabel, setProgressLabel] = useState('');
  const [error, setError] = useState<string | null>(null);

  // AI config
  const [hasApiKey, setHasApiKey] = useState<boolean | null>(null);
  const [showSettings, setShowSettings] = useState(false);

  // Review modal
  const [extractedQuestions, setExtractedQuestions] = useState<ExtractedQuestion[]>([]);
  const [showReview, setShowReview] = useState(false);

  // Drag & drop
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Context PDF — each entry has a label for display and info to retrieve it
  const [availablePdfs, setAvailablePdfs] = useState<
    { label: string; filename: string; category: 'temas' | 'resumenes' }[]
  >([]);
  const [contextPdf, setContextPdf] = useState<string>(''); // filename or ''

  // Contribution pack section
  const [copiedGenerate, setCopiedGenerate] = useState(false);
  const [copiedExtract, setCopiedExtract] = useState(false);
  const [downloadingGuide, setDownloadingGuide] = useState(false);

  // Check API key and load available PDFs on mount
  useEffect(() => {
    checkApiKey();

    // Cargar PDFs de Temas + Resúmenes de ambas fuentes (estáticos + IndexedDB)
    (async () => {
      const pdfs: { label: string; filename: string; category: 'temas' | 'resumenes' }[] = [];
      const seen = new Set<string>();

      // 1. Temas desde index.json estático
      try {
        const mapping = await loadPdfMapping(subject.name);
        for (const entry of mapping) {
          if (!seen.has(entry.pdf)) {
            seen.add(entry.pdf);
            pdfs.push({
              label: `Temas / ${entry.topicTitle || entry.pdf}`,
              filename: entry.pdf,
              category: 'temas',
            });
          }
        }
      } catch { /* sin temas estáticos */ }

      // 2. Temas desde IndexedDB (sin prefijo de categoría)
      try {
        const dbPdfs = await listStoredPdfs(subject.id);
        for (const f of dbPdfs) {
          // Los de Temas en DB no tienen prefijo; los de Resumenes sí
          if (!f.includes('/') && !seen.has(f)) {
            seen.add(f);
            pdfs.push({ label: `Temas / ${f}`, filename: f, category: 'temas' });
          }
        }

        // 3. Resúmenes desde IndexedDB (prefijo Resumenes/)
        for (const f of dbPdfs) {
          if (f.startsWith('Resumenes/') && !seen.has(f)) {
            seen.add(f);
            const name = f.replace(/^Resumenes\//, '');
            pdfs.push({ label: `Resúmenes / ${name}`, filename: f, category: 'resumenes' });
          }
        }
      } catch { /* sin PDFs en DB */ }

      setAvailablePdfs(pdfs);
    })();
  }, [subject.id, subject.name]);

  const checkApiKey = async () => {
    const ai = await getEffectiveAISettings();
    if (!ai) {
      setHasApiKey(false);
      return;
    }
    if (ai.provider === 'hoard') {
      // Hypatia local (solo en modo hoard): usable only when the server reports a text model
      if (import.meta.env.VITE_HOARD !== '1') { setHasApiKey(false); return; }
      const { getCapabilities } = await import('@/data/hoardClient');
      setHasApiKey((await getCapabilities()).llm);
    }
    else if (ai.provider === 'openai' && ai.openaiApiKey) setHasApiKey(true);
    else if (ai.provider === 'anthropic' && ai.anthropicApiKey) setHasApiKey(true);
    else if (ai.provider === 'webllm') setHasApiKey(true); // No API key needed
    else setHasApiKey(false);
  };

  // ── File selection ──

  const handleFileSelect = useCallback((f: File) => {
    setFile(f);
    setError(null);
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragging(true);
  }, []);

  const handleDragLeave = useCallback(() => {
    setDragging(false);
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      const f = e.dataTransfer.files[0];
      if (f) handleFileSelect(f);
    },
    [handleFileSelect],
  );

  // ── Extract questions ──

  const handleExtract = async () => {
    let documentText = '';
    let imageBase64: string | undefined;

    setExtracting(true);
    setError(null);
    setProgress(0);

    try {
      // Step 1: Get text (either from file or free text)
      if (inputMode === 'text') {
        if (!freeText.trim()) {
          setError('Por favor escribe o pega algún texto primero.');
          setExtracting(false);
          return;
        }
        documentText = freeText;
        setProgressLabel('Generando guía de referencia...');
        setProgress(0.3);
      } else {
        if (!file) {
          setError('Por favor selecciona un archivo primero.');
          setExtracting(false);
          return;
        }
        setProgressLabel('Extrayendo texto del archivo...');
        const extracted = await extractFileContent(file, (p) => {
          setProgress(p * 0.3); // 0-30% for file extraction
        });
        documentText = extracted.text;
        imageBase64 = extracted.imageBase64;
      }

      if (!documentText.trim() && !imageBase64) {
        throw new Error('No se pudo extraer texto. ¿Está vacío o es un PDF escaneado sin OCR?');
      }

      setProgress(0.3);
      setProgressLabel('Generando guía de referencia...');

      // Step 2: Generate contribution guide for this subject (exact slugs)
      const contributionGuide = await generateSubjectGuide(subject.id);

      // Step 2b: Extract context PDF text if selected
      let contextText: string | undefined;
      if (contextPdf) {
        setProgressLabel('Extrayendo texto del PDF de contexto...');
        const selected = availablePdfs.find((p) => p.filename === contextPdf);

        // Intentar IndexedDB/FSA primero
        let pdfUrl = await getPdfBlobUrl(subject.id, contextPdf);
        let isBlob = !!pdfUrl;

        // Fallback a recurso estático (solo para Temas)
        if (!pdfUrl && selected?.category === 'temas') {
          pdfUrl = getPdfUrl(subject.name, contextPdf);
          isBlob = false;
        }

        if (pdfUrl) {
          try {
            const pdfResult = await extractPdfText(pdfUrl);
            contextText = pdfResult.blocks.map((b) => b.text).join('\n\n');
          } finally {
            if (isBlob) URL.revokeObjectURL(pdfUrl);
          }
        }
      }

      setProgress(0.35);
      setProgressLabel('Enviando a la IA...');

      // Step 3: Get AI provider
      const provider = await getActiveProvider();

      // Step 4: Build topic list
      const topicList = topics.map((t) => ({
        topicKey: slugify(t.title),
        topicTitle: t.title,
      }));

      setProgress(0.4);
      setProgressLabel(
        mode === 'generate'
          ? 'Generando preguntas nuevas...'
          : 'Extrayendo preguntas del documento...',
      );

      // Step 5: Call AI with contribution guide embedded
      const extracted = await provider.extractQuestions({
        documentText,
        subjectKey: slugify(subject.name),
        subjectName: subject.name,
        topics: topicList,
        mode,
        maxQuestions,
        imageBase64,
        contributionGuide,
        contextText,
      });

      setProgress(1);
      setProgressLabel(`${extracted.length} preguntas encontradas`);

      if (extracted.length === 0) {
        setError('La IA no encontró preguntas en el documento. Prueba con otro archivo o cambia el modo.');
        return;
      }

      // Step 6: Show review modal
      setExtractedQuestions(extracted);
      setShowReview(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExtracting(false);
    }
  };

  // ── Contribution guide ──

  const handleDownloadGuide = async () => {
    setDownloadingGuide(true);
    try {
      await downloadContributionGuide();
    } finally {
      setDownloadingGuide(false);
    }
  };

  const handleCopyGenerate = () => {
    navigator.clipboard.writeText(PROMPT_GENERATE).then(() => {
      setCopiedGenerate(true);
      setTimeout(() => setCopiedGenerate(false), 2000);
    });
  };

  const handleCopyExtract = () => {
    navigator.clipboard.writeText(PROMPT_EXTRACT).then(() => {
      setCopiedExtract(true);
      setTimeout(() => setCopiedExtract(false), 2000);
    });
  };

  // ── Import accepted questions ──

  const handleImport = async (accepted: AcceptedQuestion[]) => {
    let imported = 0;

    for (const { question: q, topicId } of accepted) {
      try {
        const newQuestion: Omit<Question, 'id' | 'createdAt' | 'updatedAt' | 'contentHash'> = {
          subjectId: subject.id,
          topicId,
          type: q.type,
          prompt: q.prompt,
          explanation: q.explanation,
          difficulty: q.difficulty as Question['difficulty'],
          tags: q.tags,
          origin: q.origin ?? (mode === 'generate' ? 'alumno' : 'examen_anterior'),
          options: q.options,
          correctOptionIds: q.correctOptionIds,
          modelAnswer: q.modelAnswer,
          keywords: q.keywords,
          numericAnswer: q.numericAnswer,
          clozeText: q.clozeText,
          blanks: q.blanks,
          createdBy: 'IA',
          stats: { seen: 0, correct: 0, wrong: 0 },
        };

        await createQuestion(newQuestion);
        imported++;
      } catch (err) {
        console.error('Error importing question:', err);
      }
    }

    // Refresh questions list
    await loadQuestions(subject.id);

    setShowReview(false);
    setFile(null);
    setFreeText('');
    setExtractedQuestions([]);
    setError(null);
    setProgressLabel(`${imported} preguntas importadas correctamente`);
    setProgress(0);

    // Clear success message after 5s
    setTimeout(() => setProgressLabel(''), 5000);
  };

  // ── Render ──

  const subjectKey = slugify(subject.name);

  return (
    <div className="flex flex-col">
      <div className="h-herr">
        <div className="h-seg" role="group" aria-label="Qué hacer">
          <button type="button" aria-pressed={mode === 'extract'} onClick={() => setMode('extract')} title="Saca las preguntas que ya trae un examen o un test">Extraer preguntas</button>
          <button type="button" aria-pressed={mode === 'generate'} onClick={() => setMode('generate')} title="Escribe preguntas nuevas a partir de apuntes">Crear nuevas</button>
        </div>
        <div className="h-seg" role="group" aria-label="De dónde">
          <button type="button" aria-pressed={inputMode === 'file'} onClick={() => setInputMode('file')}>De un archivo</button>
          <button type="button" aria-pressed={inputMode === 'text'} onClick={() => setInputMode('text')}>De un texto</button>
        </div>
        <span className="h-crece" />
        {hasApiKey && <Button variant="ghost" onClick={() => setShowSettings(true)}>Modelo</Button>}
      </div>
      {hasApiKey === false && (
        <div className="h-aviso"><span className="h-crece">Falta elegir el modelo que lee los archivos.</span><Button size="sm" variant="secondary" onClick={() => setShowSettings(true)}>Elegir modelo</Button></div>
      )}
      {error && <p className="h-aviso" role="alert">{error}</p>}
      {!extracting && !error && progressLabel && <p className="h-aviso" role="status">{progressLabel}</p>}

      <div className="extraer">
        {inputMode === 'file' ? (
          <button type="button" className="soltar" data-suelta={dragging || undefined} onDragOver={handleDragOver} onDragLeave={handleDragLeave} onDrop={handleDrop} onClick={() => fileInputRef.current?.click()}>
            {file ? <><b>{file.name}</b><span>{(file.size / 1024).toFixed(0)} KB, pulsa para cambiarlo</span></> : <><b>Suelta aquí un archivo</b><span>o pulsa para elegirlo. PDF, DOCX, TXT, MD, JPG o PNG</span></>}
          </button>
        ) : (
          <textarea className="h-campo w-full" value={freeText} onChange={(e) => setFreeText(e.target.value)} rows={10} aria-label="Texto" placeholder="Pega aquí los apuntes o el examen" />
        )}
        <input ref={fileInputRef} type="file" accept={ACCEPT} className="hidden"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFileSelect(f); e.target.value = ''; }} />
        {mode === 'generate' && (
          <div className="flex flex-wrap gap-3">
            <Select label="Tema" value={selectedTopicId} onChange={(e) => setSelectedTopicId(e.target.value)}>
              {topics.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </Select>
            <Select label="Preguntas" value={maxQuestions} onChange={(e) => setMaxQuestions(Number(e.target.value))}>
              {[5, 10, 20, 30, 50].map((n) => <option key={n} value={n}>{n}</option>)}
            </Select>
          </div>
        )}
        {availablePdfs.length > 0 && (
          <Select label="PDF que ayuda a reconocer los temas" value={contextPdf} onChange={(e) => setContextPdf(e.target.value)}>
            <option value="">Ninguno</option>
            {availablePdfs.map((pdf) => <option key={pdf.filename} value={pdf.filename}>{pdf.label}</option>)}
          </Select>
        )}
        {extracting && <div className="flex flex-col gap-1"><Progress value={progress} max={1} /><p className="text-ink-400">{progressLabel}</p></div>}
        <div>
          <Button onClick={handleExtract} loading={extracting}
            disabled={(inputMode === 'file' && !file) || (inputMode === 'text' && !freeText.trim()) || hasApiKey === false || extracting}>
            {extracting ? 'Leyendo…' : mode === 'generate' ? `Crear ${maxQuestions} preguntas` : 'Extraer preguntas'}
          </Button>
        </div>
      </div>

      <div className="extraer">
        <h2>Con otro asistente</h2>
        <p className="text-ink-400">Dale la guía, que lleva tus asignaturas y temas exactos, y uno de estos textos. Lo que devuelva se importa en Ajustes, Importar contribuciones.</p>
        <div><Button variant="secondary" onClick={handleDownloadGuide} loading={downloadingGuide} disabled={downloadingGuide}>Descargar la guía</Button></div>
        {/* Prompt templates */}
        <div className="flex flex-col gap-3">

          {/* Generate prompt */}
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between">
              <span className="text-xs text-ink-300">Generar preguntas desde apuntes</span>
              <button
                onClick={handleCopyGenerate}
                className="h-btn h-btn-0 h-btn-s"
              >
                {copiedGenerate ? 'Copiado' : 'Copiar'}
              </button>
            </div>
            <pre className="guion">
              {PROMPT_GENERATE}
            </pre>
          </div>

          {/* Extract prompt */}
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between">
              <span className="text-xs text-ink-300">Extraer desde examen o test</span>
              <button
                onClick={handleCopyExtract}
                className="h-btn h-btn-0 h-btn-s"
              >
                {copiedExtract ? 'Copiado' : 'Copiar'}
              </button>
            </div>
            <pre className="guion">
              {PROMPT_EXTRACT}
            </pre>
          </div>
        </div>
      </div>

      {/* ── Settings modal ── */}
      <AISettingsPanel
        open={showSettings}
        onClose={() => setShowSettings(false)}
        onSaved={() => {
          setShowSettings(false);
          checkApiKey();
        }}
      />

      {/* ── Review modal ── */}
      <AIReviewModal
        open={showReview}
        questions={extractedQuestions}
        topics={topics}
        sourceFileName={file?.name ?? ''}
        mode={mode}
        onImport={handleImport}
        onCancel={() => {
          setShowReview(false);
          setExtractedQuestions([]);
        }}
      />
    </div>
  );
}
