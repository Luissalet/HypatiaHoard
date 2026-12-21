import { Icon } from '@/ui/components/Icon';
import { serverIdFor } from '@/data/hoardSync';
import { CopyFamilyAddress, familyAddress, useFamilyArrival, hoardThing } from '@/ui/components/FamilyAddress';
import { useCopilotDraft } from '@/ui/hooks/useCopilotDraft';
import { useEffect, useRef, useState, useCallback, lazy, Suspense } from 'react';
import { changedFields } from '@/data/copilotCore';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { originsCopy, OriginName, OriginsList, useOrigins } from '@/ui/components/Origins';
import { sourceRefLabel } from '@/ui/components/QuestionForm';
import { Decide, Marked, ProposalsBar, QuestionChanges, useSubjectChanges } from '@/ui/components/Proposals';
import { MenuButton } from '@/ui/components/Menu';
import { dayText, localDay } from '@/ui/shell/appData';
import { useStore } from '@/ui/store';
import {
  Button, Card, Modal, Input, Tabs, Badge, TypeBadge, Difficulty,
  EmptyState, StatsSummary, Select,
  TYPE_LABEL,
} from '@/ui/components';
import { QuestionForm } from '@/ui/components/QuestionForm';
import { PageCardForm } from '@/ui/components/PageCardForm';
import { PdfViewer, type PdfViewerHandle } from '@/ui/components/PdfViewer';
import { MdContent } from '@/ui/components/MdContent';
import { renderMd } from '@/utils/renderMd';
import { QuestionPreviewContent } from '@/ui/components/QuestionPreview';
import { KeyConceptsTab } from '@/ui/components/KeyConceptsTab';
import { AIExtractionTab } from '@/ui/components/AIExtractionTab';
import { PdfExportModal } from '@/ui/components/PdfExportModal';
import { generateQuestionsPDF, downloadBlob } from '@/utils/pdfExport';

import { savePdfBlob, savePdfToServer, getPdfBlobUrl, listStoredPdfs, deleteStoredPdf } from '@/data/pdfStorage';
import { checkStorageQuota, isFsaSupported } from '@/data/fsaStorage';
import type { Topic, Question, QuestionOrigin, QuestionType, Exam } from '@/domain/models';
import { ExamsTab } from '@/ui/components/ExamsTab';
import { slugify } from '@/domain/normalize';
import { getResourceBlobUrl,loadCategoryFromDB } from '@/data/resourceFromDB';
import { loadPdfMapping, getPdfUrl, resourcesUrl, loadSubjectExtraInfo } from '@/data/resourceLoader';
import type { GptLink } from '@/domain/models';
import { exportContributionPackByIds, previewContributionPack, importContributionPack, type ContributionPackPreview } from '@/data/contributionImport';
import { downloadJSON } from '@/data/exportImport';
import { exportToAnkiTsv, downloadAnkiFile } from '@/utils/ankiExport';
import { getTopicWavCacheKey, getResourceWavCacheKey, hasWavEntry } from '@/utils/backgroundSynthesis';
import type { SynthesisProgress } from '@/utils/backgroundSynthesis';
import { useHoardMode, isHoardMode } from '@/data/hoardMode';
type TabId = 'topics' | 'questions' | 'practice' | 'plan' | 'exams' | 'resources' | 'concepts' | 'chatbots' | 'ia';

// Plan de estudio: computed by the local server, so it only exists in the Hoard build.
const StudyPlanPanel = import.meta.env.VITE_HOARD === '1'
  ? lazy(() => import('@/ui/components/StudyPlanPanel').then((m) => ({ default: m.StudyPlanPanel })))
  : null;

const TYPE_LABELS_MAP: Record<QuestionType, string> = {
  TEST: 'Test',
  DESARROLLO: 'Desarrollo',
  COMPLETAR: 'Completar',
  PRACTICO: 'Práctico',
};

const ORIGIN_LABELS: Record<QuestionOrigin, string> = {
  test: 'Test',
  examen_anterior: 'Examen ant.',
  clase: 'Clase',
  alumno: 'Alumno',
};

const ORIGIN_COLORS: Record<QuestionOrigin, 'amber' | 'rose' | 'blue' | 'sage'> = {
  test: 'amber',
  examen_anterior: 'rose',
  clase: 'blue',
  alumno: 'sage',
};

// ── Helper: check if question belongs to a topic (supports multi-topic) ─────
function questionBelongsToTopic(q: Question, topicId: string): boolean {
  if (q.topicId === topicId) return true;
  if (q.topicIds && q.topicIds.includes(topicId)) return true;
  return false;
}

// ── Resource file entry ─────────────────────────────────────────────────────
interface ResourceFile {
  name: string;
  path: string;
  type: string; // extension
  /** ID del tema asociado (solo para categoría Temas) */
  topicId?: string;
}

interface SubCategory {
  name: string;
  files: ResourceFile[];
}

interface ResourceCategory {
  name: string;
  slug: string;
  files: ResourceFile[];
  subcategories?: SubCategory[];
}

// ── Preview: enunciado + respuesta resuelta ─────────────────────────────────
// (QuestionPreviewContent is now imported from @/ui/components/QuestionPreview)

// ── Botón "Copiar enlace" — copia la URL actual al portapapeles ──────────────
function CopyLinkButton({ subjectId, tab }: { subjectId: string | undefined; tab: string }) {
  const [copied, setCopied] = useState(false);

  if (!subjectId) return null;

  const handleCopy = async () => {
    // Construimos la URL con hash que apunta directamente a esta asignatura y pestaña
    const url = `${window.location.origin}${window.location.pathname}#/subject/${subjectId}?tab=${tab}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback para navegadores sin Clipboard API
      const ta = document.createElement('textarea');
      ta.value = url;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <button
      onClick={handleCopy}
      title={copied ? '¡Enlace copiado!' : 'Copiar enlace a esta asignatura'}
      aria-label={copied ? 'Enlace copiado' : 'Copiar enlace a esta asignatura'}
      className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-all duration-150 ${
        copied
          ? 'bg-sage-600/20 text-sage-400 border border-sage-600/30'
          : 'text-ink-400 hover:text-ink-200 hover:bg-ink-800 border border-transparent'
      }`}
    >
      {copied ? (
        <>
          <svg className="w-3.5 h-3.5" viewBox="0 0 20 20" fill="currentColor">
            <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
          </svg>
          <span className="hidden sm:inline">Copiado</span>
        </>
      ) : (
        <>
          <svg className="w-3.5 h-3.5" viewBox="0 0 20 20" fill="currentColor">
            <path d="M12.586 4.586a2 2 0 112.828 2.828l-3 3a2 2 0 01-2.828 0 1 1 0 00-1.414 1.414 4 4 0 005.656 0l3-3a4 4 0 00-5.656-5.656l-1.5 1.5a1 1 0 101.414 1.414l1.5-1.5zm-5 5a2 2 0 012.828 0 1 1 0 101.414-1.414 4 4 0 00-5.656 0l-3 3a4 4 0 105.656 5.656l1.5-1.5a1 1 0 10-1.414-1.414l-1.5 1.5a2 2 0 11-2.828-2.828l3-3z" />
          </svg>
          <span className="hidden sm:inline">Copiar enlace</span>
        </>
      )}
    </button>
  );
}

// ── WAV status icon ─────────────────────────────────────────────────────────
/**
 * Muestra el estado del caché WAV para un topic:
 *   ○  sin caché (círculo vacío gris)
 *   ⟳  sintetizando (spinner naranja)
 *   ✓  cacheado (círculo con tick verde)
 */
function WavStatusIcon({
  topicId,
  synthesisJobs,
}: {
  topicId: string;
  synthesisJobs: Record<string, SynthesisProgress>;
}) {
  const [cached, setCached] = useState<boolean | null>(null);

  // Check active synthesis job for this topic
  const job = Object.values(synthesisJobs).find((j) => j.topicId === topicId);
  const isDownloading = !!job && job.status !== 'done' && job.status !== 'error';

  useEffect(() => {
    const cacheKey = getTopicWavCacheKey(topicId);
    if (!cacheKey) {
      setCached(false);
      return;
    }
    hasWavEntry(cacheKey).then((has) => setCached(has));
  }, [topicId, synthesisJobs]); // re-check when jobs change

  if (isDownloading) {
    const pct = job!.total > 0 ? Math.round((job!.current / job!.total) * 100) : 0;
    return (
      <span
        title={`Generando audio WAV… ${pct}%`}
        className="flex items-center gap-1 text-amber-400"
      >
        {/* Spinner */}
        <svg className="w-3.5 h-3.5 animate-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <circle cx="12" cy="12" r="9" strokeOpacity="0.25" />
          <path d="M12 3a9 9 0 0 1 9 9" strokeLinecap="round" />
        </svg>
        <span className="text-dato font-mono">{pct}%</span>
      </span>
    );
  }

  if (cached) {
    return (
      <span title="Audio WAV cacheado" className="text-sage-400">
        {/* Circle with tick */}
        <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <circle cx="12" cy="12" r="9" strokeOpacity="0.6" />
          <path d="M8 12l3 3 5-5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
    );
  }

  // Not yet cached / unknown
  return (
    <span title="Audio WAV no generado" className="text-ink-600">
      {/* Empty circle */}
      <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="12" r="9" />
      </svg>
    </span>
  );
}

// ── Resource WAV status icon ─────────────────────────────────────────────────
/**
 * Muestra el estado del caché WAV para un recurso (PDF de Otros recursos):
 *   ○  sin caché (gris)
 *   ⟳  sintetizando (spinner naranja)
 *   ✓  cacheado (verde)
 */
function ResourceWavStatusIcon({
  resourceFile,
  synthesisJobs,
}: {
  resourceFile: string;
  synthesisJobs: Record<string, SynthesisProgress>;
}) {
  const [cached, setCached] = useState<boolean | null>(null);

  // Check active synthesis job for this resource file
  // Jobs for resources use resourceFile as pdfFilename, and resourceFile as topicId
  const job = Object.values(synthesisJobs).find(
    (j) => j.pdfFilename === resourceFile || j.topicId === resourceFile,
  );
  const isDownloading = !!job && job.status !== 'done' && job.status !== 'error';

  useEffect(() => {
    const cacheKey = getResourceWavCacheKey(resourceFile);
    if (!cacheKey) { setCached(false); return; }
    hasWavEntry(cacheKey).then((has) => setCached(has));
  }, [resourceFile, synthesisJobs]); // re-check when jobs change (may have finished)

  if (isDownloading) {
    const pct = job!.total > 0 ? Math.round((job!.current / job!.total) * 100) : 0;
    return (
      <span
        title={`Generando audio WAV… ${pct}%`}
        className="flex items-center gap-1 text-amber-400"
      >
        {/* Spinner */}
        <svg className="w-3.5 h-3.5 animate-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <circle cx="12" cy="12" r="9" strokeOpacity="0.25" />
          <path d="M12 3a9 9 0 0 1 9 9" strokeLinecap="round" />
        </svg>
        <span className="text-dato font-mono">{pct}%</span>
      </span>
    );
  }

  if (cached) {
    return (
      <span title="Audio WAV cacheado" className="text-sage-400">
        <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <circle cx="12" cy="12" r="9" strokeOpacity="0.6" />
          <path d="M8 12l3 3 5-5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
    );
  }

  return (
    <span title="Audio WAV no generado" className="text-ink-600">
      <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="12" r="9" />
      </svg>
    </span>
  );
}

/** Asks for one PDF of this computer. */
function pickPdf(done: (file: File) => void) {
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = 'application/pdf';
  input.onchange = () => { const file = input.files?.[0]; if (file) done(file); };
  input.click();
}

export function SubjectView() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const navigate = useNavigate();
  const hoard = useHoardMode();
  const [searchParams] = useSearchParams();
  const {
    subjects, topics, questions, settings, keyConcepts, exams,
    loadSubjects, loadTopics, loadQuestions, loadKeyConcepts, loadExams,
    createTopic, updateTopic, deleteTopic,
    createQuestion, updateQuestion, deleteQuestion, duplicateQuestion,
    createKeyConcept, updateKeyConcept, deleteKeyConcept,
    createExam, updateExam, deleteExam, duplicateExam,
    synthesisJobs,
  } = useStore();

  const subject = subjects.find((s) => s.id === subjectId);
  const initialTab = (searchParams.get('tab') as TabId | null) ?? 'topics';
  const autostart = searchParams.get('autostart') ?? '';
  const [tab, setTab] = useState<TabId>(initialTab);
  const arrivedSubject = searchParams.has('arrived');
  const arrivedItem = searchParams.get('arrivedItem');
  const [arrivalTarget, setArrivalTarget] = useState<HTMLElement | null>(null);
  const titleAtArrival = arrivedSubject
    ? subjects.find((item) => item.id === subjectId)?.name
    : topics.find((item) => item.id === arrivedItem && item.subjectId === subjectId)?.title;
  const announcement = useFamilyArrival(arrivalTarget, titleAtArrival || '');

  const [filterTopic, setFilterTopic] = useState(searchParams.get('topic') ?? '');
  const [filterType, setFilterType] = useState('');
  const [filterOrigin, setFilterOrigin] = useState('');
  const [filterText, setFilterText] = useState('');
  const [searchText, setSearchText] = useState('');
  // D3: Filter by author
  const [filterAuthor, setFilterAuthor] = useState('');
  // C2: Selection mode for selective export
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  // Question list view mode (card vs compact list)
  const [questionView, setQuestionView] = useState<'card' | 'list'>('card');
  // PDF export modal
  const [pdfExportOpen, setPdfExportOpen] = useState(false);
  const [pdfOriginFilter, setPdfOriginFilter] = useState<string>('');
  // Contribution pack export modal
  const [contribExportOpen, setContribExportOpen] = useState(false);
  const [contribOnlyMine, setContribOnlyMine] = useState(false);
  // Anki export modal
  const [ankiExportOpen, setAnkiExportOpen] = useState(false);
  // Subject-level contribution pack import
  const [subjectPackPreview, setSubjectPackPreview] = useState<ContributionPackPreview | null>(null);
  const [subjectImporting, setSubjectImporting] = useState(false);
  const [subjectImportMsg, setSubjectImportMsg] = useState('');
  const [subjectPreviewSampleQuestion, setSubjectPreviewSampleQuestion] = useState<Question | null>(null);

  // Importa un contribution pack (normal o "loose") directamente en esta asignatura.
  const handleSubjectPackFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    e.target.value = '';
    try {
      const { parseImportFile } = await import('@/data/exportImport');
      const raw = await parseImportFile(file);
      const preview = await previewContributionPack(raw, subjectId);
      if ('error' in preview) {
        alert('Error al leer el pack: ' + preview.error);
      } else {
        setSubjectImportMsg('');
        setSubjectPackPreview(preview);
      }
    } catch (err) {
      alert('Error: ' + String(err));
    }
  };

  // Bulk operations
  const [bulkTopicId, setBulkTopicId] = useState('');
  const [bulkTag, setBulkTag] = useState('');

  const [topicModal, setTopicModal] = useState(false);
  const [editingTopic, setEditingTopic] = useState<Topic | null>(null);
  const [topicTitle, setTopicTitle] = useState('');
  useCopilotDraft('topic', editingTopic?.id, { subjectId, title: topicTitle }, topicModal);
  const [questionModal, setQuestionModal] = useState(false);
  const [pageModal, setPageModal] = useState(false);
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null);
  const packInput = useRef<HTMLInputElement>(null);
  const [chosenId, setChosenId] = useState<string>();
  const proposed = useSubjectChanges(subjectId, hoard, setChosenId);
  const origins = useOrigins(subjectId, hoard);
  const looked = (changed: number) => {
    const copy = originsCopy();
    (window as unknown as { hoardGestures?: { toast?: (text: string) => void } }).hoardGestures?.toast?.(changed ? copy.changedToast(changed) : copy.same);
    if (changed) setTab('questions');
  };
  const [previewQuestion, setPreviewQuestion] = useState<Question | null>(null);
  // Open by URI: ?question=<id> opens that question's preview once the bank has it (once per visit).
  const focusQuestion = searchParams.get('question');
  const [focusQuestionDone, setFocusQuestionDone] = useState(false);
  useEffect(() => {
    if (!focusQuestion || focusQuestionDone) return;
    const q = questions.find((x) => x.id === focusQuestion && x.subjectId === subjectId);
    if (!q) return;
    setFocusQuestionDone(true);
    setChosenId(q.id);
    if (matchMedia('(max-width:760px)').matches) setPreviewQuestion(q);
  }, [focusQuestion, focusQuestionDone, questions, subjectId]);

  // Lista combinada: resources/ estáticos + IndexedDB
  const [pdfList, setPdfList] = useState<string[]>([]);

  // Drag & drop state per topic (topicId → is dragging over)
  const [draggingOver, setDraggingOver] = useState<string | null>(null);
  const [uploading, setUploading] = useState<string | null>(null); // topicId uploading

  // Resources tab: set of prefixed filenames stored in IndexedDB (e.g. "Examenes/file.pdf")
  const [resourceDbFiles, setResourceDbFiles] = useState<Set<string>>(new Set());

  // B2: Drag & drop reorder state
  const [reorderDragIdx, setReorderDragIdx] = useState<number | null>(null);
  const [reorderOverIdx, setReorderOverIdx] = useState<number | null>(null);

  // ── GPT Links ────────────────────────────────────────────────────────────
  const [gptLinks, setGptLinks] = useState<GptLink[]>([]);

  // Modal ver PDF
  const [viewPdfTopic, setViewPdfTopic] = useState<Topic | null>(null);
  const [viewPdfUrl, setViewPdfUrl] = useState<string | null>(null);
  const topicPdfViewerRef = useRef<PdfViewerHandle>(null);
  const activeObjectUrlRef = useRef<string | null>(null);

  // PDF text selection → create question
  const [pdfSelectedText, setPdfSelectedText] = useState<string>('');
  const [createFromPdf, setCreateFromPdf] = useState(false);

  // Resources tab state
  const [resources, setResources] = useState<ResourceCategory[]>([]);

  // Aviso de almacenamiento lleno al intentar subir archivos
  const [storageAlert, setStorageAlert] = useState<{ msg: string; suggestFsa: boolean } | null>(null);
  const [resourcesLoading, setResourcesLoading] = useState(false);

  useEffect(() => {
    if (!subjects.length) loadSubjects();
  }, []);

  useEffect(() => {
    if (subjectId) {
      loadTopics(subjectId);
      loadQuestions(subjectId);
      loadKeyConcepts(subjectId);
      loadExams(subjectId);
    }
  }, [subjectId]);

  // Carga lista de PDFs y sincroniza bidireccional: DB → index.json y index.json → DB
  const refreshPdfList = useCallback(async () => {
    if (!subject || !subjectId) return;
    const currentTopics = topics.filter(t => t.subjectId === subjectId);

    const [mapping, dbList] = await Promise.all([
      loadPdfMapping(subject.name),
      listStoredPdfs(subjectId),
    ]);

    // index.json → DB: asignar PDFs a temas que coincidan por topicTitle y aún no tengan PDF
    for (const entry of mapping) {
      if (!entry.topicTitle || !entry.pdf) continue;
      const topic = currentTopics.find(
        t => !t.pdfFilename && t.title.trim().toLowerCase() === entry.topicTitle.trim().toLowerCase()
      );
      if (topic) {
        await updateTopic(topic.id, { pdfFilename: entry.pdf });
      }
    }

    // DB → index.json: sincronizar temas que ya tienen pdfFilename pero no están en el mapeo
    const topicsWithPdf = currentTopics.filter(t => t.pdfFilename);
    if (topicsWithPdf.length > 0) {
      const entriesToSync = topicsWithPdf
        .filter(t => !mapping.some(e => e.pdf === t.pdfFilename && e.topicTitle))
        .map(t => ({ topicTitle: t.title, pdf: t.pdfFilename! }));

      // Dev-server endpoint; under Hypatia's Hoard /api is the local server, which lacks it.
      if (entriesToSync.length > 0 && !isHoardMode()) {
        fetch('/api/sync-pdf-mapping', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ slug: slugify(subject.name), entries: entriesToSync }),
        }).catch(() => { /* solo disponible en dev, ignorar en prod */ });
      }
    }

    const staticList = mapping.map(e => e.pdf);
    const merged = Array.from(new Set([...staticList, ...dbList]));
    setPdfList(merged);
  }, [subject?.name, subjectId, topics]);

  useEffect(() => {
    refreshPdfList();
  }, [refreshPdfList]);

  // ── Cargar GPT links desde extra_info.json ───────────────────────────────
  useEffect(() => {
    if (!subject) return;
    loadSubjectExtraInfo(subject.name).then((info) => {
      setGptLinks(info?.gptLinks ?? []);
    });
  }, [subject?.name]);

  // Load resources when tab changes to 'resources'
  useEffect(() => {
    if (tab !== 'resources' || !subject) return;
    loadResources();
  }, [tab, subject?.name]);

  const loadResources = async () => {
  if (!subject || !subjectId) return;
  setResourcesLoading(true);
  const slug = slugify(subject.name);
  const categories: ResourceCategory[] = [];

  // Try to load each resource category
  for (const cat of [
    { name: 'Resúmenes', slug: 'Resumenes' },
    { name: 'Exámenes', slug: 'Examenes' },
    { name: 'Práctica', slug: 'Practica' },
    
  ]) {
    // Cargar de ambas fuentes (estática + IndexedDB) y fusionar.
    // Solo estática no es suficiente porque el .gitignore excluye los archivos
    // reales (solo commitea index.json). Los usuarios que importan el ZIP
    // tienen los archivos en IndexedDB pero el index.json estático sigue presente.
    let staticFiles: ResourceFile[] = [];
    let staticSubcats: SubCategory[] | undefined;
    let dbFiles: ResourceFile[] = [];
    let dbSubcats: SubCategory[] | undefined;

    // 1. Intentar cargar desde archivos estáticos
    try {
      const res = await fetch(resourcesUrl(`resources/${slug}/${cat.slug}/index.json`), { cache: 'no-cache' });
      if (res.ok) {
        const ct = res.headers.get('Content-Type') ?? '';
        // Asegurarse de que es un JSON real y no el SPA catch-all
        if (ct.includes('json') || !ct.includes('text/html')) {
          const data = await res.json();
          staticFiles = data.files ?? [];
          staticSubcats = data.subcategories;
        }
      }
    } catch {
      // Static file not available
    }

    // 2. Cargar desde IndexedDB
    try {
      const dbData = await loadCategoryFromDB(subjectId, cat.slug);
      dbFiles = dbData.files ?? [];
      dbSubcats = dbData.subcategories;
    } catch (err) {
      console.error(`Error loading ${cat.slug} from IndexedDB:`, err);
    }

    // 3. Fusionar: usar la fuente que tenga más archivos, o combinar ambas
    //    eliminando duplicados por nombre de archivo
    const mergeFiles = (a: ResourceFile[], b: ResourceFile[]): ResourceFile[] => {
      const seen = new Set(a.map(f => f.name));
      return [...a, ...b.filter(f => !seen.has(f.name))];
    };
    const mergeSubcats = (a?: SubCategory[], b?: SubCategory[]): SubCategory[] | undefined => {
      if (!a?.length && !b?.length) return undefined;
      if (!a?.length) return b;
      if (!b?.length) return a;
      const map = new Map<string, ResourceFile[]>();
      for (const sc of a) map.set(sc.name, [...sc.files]);
      for (const sc of b) {
        const existing = map.get(sc.name);
        if (existing) {
          const seen = new Set(existing.map(f => f.name));
          existing.push(...sc.files.filter(f => !seen.has(f.name)));
        } else {
          map.set(sc.name, [...sc.files]);
        }
      }
      return Array.from(map.entries()).map(([name, files]) => ({ name, files }));
    };

    const mergedFiles = mergeFiles(staticFiles, dbFiles);
    const mergedSubcats = mergeSubcats(staticSubcats, dbSubcats);

    categories.push({
      name: cat.name,
      slug: cat.slug,
      files: mergedFiles,
      subcategories: mergedSubcats,
    });
  }

  // Compute the set of resource files stored in IndexedDB (for delete buttons)
  const RESOURCE_SLUGS = ['Examenes', 'Resumenes', 'Practica'];
  const allStored = await listStoredPdfs(subjectId);
  const dbSet = new Set(allStored.filter(f => RESOURCE_SLUGS.some(slug => f.startsWith(`${slug}/`))));
  setResourceDbFiles(dbSet);

  // ── 4. Añadir categoría "Temas" con los PDFs vinculados a temas ──
  const currentTopics = topics
    .filter((t) => t.subjectId === subjectId && t.pdfFilename)
    .sort((a, b) => a.order - b.order || a.title.localeCompare(b.title, 'es', { numeric: true }));

  if (currentTopics.length > 0) {
    const temaFiles: ResourceFile[] = currentTopics.map((t) => ({
      name: t.pdfFilename!,
      path: t.pdfFilename!,
      type: 'pdf',
      topicId: t.id,
    }));
    // Insertar al principio
    categories.unshift({
      name: 'Temas',
      slug: 'Temas',
      files: temaFiles,
      subcategories: undefined,
    });
  }

  setResources(categories);
  setResourcesLoading(false);
};

// ── Upload resources to IndexedDB / FSA ──────────────────────────────────
const handleResourceUpload = async (categorySlug: string, files: FileList) => {
  if (!subjectId) return;
  const totalSize = Array.from(files).reduce((sum, f) => sum + f.size, 0);
  const quota = await checkStorageQuota(totalSize);
  if (!quota.ok) {
    setStorageAlert({
      msg: `No hay espacio suficiente en el navegador para estos archivos (${(totalSize / 1024 / 1024).toFixed(1)} MB necesarios, ${(quota.availableBytes / 1024 / 1024).toFixed(0)} MB libres).`,
      suggestFsa: isFsaSupported() && !quota.fsaConfigured,
    });
    return;
  }
  if (!quota.fsaConfigured && quota.percentUsed > 80) {
    setStorageAlert({
      msg: `Almacenamiento al ${Math.round(quota.percentUsed)}%. Los archivos se subirán pero puede que quede poco espacio.`,
      suggestFsa: isFsaSupported(),
    });
    // No bloqueamos — dejamos subir con la advertencia visible
  }
  for (const file of Array.from(files)) {
    const prefixedFilename = `${categorySlug}/${file.name}`;
    await savePdfBlob(subjectId, prefixedFilename, file);
  }
  await loadResources();
};

const handleResourceDelete = async (categorySlug: string, filename: string) => {
  if (!subjectId) return;
  const prefixedFilename = `${categorySlug}/${filename}`;
  await deleteStoredPdf(subjectId, prefixedFilename);
  await loadResources();
};

  // Limpiar blob URL al cerrar el modal
  useEffect(() => {
    if (!viewPdfTopic) {
      if (activeObjectUrlRef.current) {
        URL.revokeObjectURL(activeObjectUrlRef.current);
        activeObjectUrlRef.current = null;
      }
      setViewPdfUrl(null);
    }
  }, [viewPdfTopic]);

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

  const subjectTopics = topics
  .filter((t) => t.subjectId === subjectId)
  .sort((a, b) => a.order - b.order || a.title.localeCompare(b.title, 'es', { numeric: true }));
  const subjectQuestions = questions.filter((q) => q.subjectId === subjectId);

  const filteredQuestions = subjectQuestions.filter((q) => {
    if (searchText.trim()) {
      const terms = searchText.toLowerCase().split(/\s+/);
      const hay = [
        q.prompt,
        q.explanation ?? '',
        q.modelAnswer ?? '',
        ...(q.tags ?? []),
        ...(q.options?.map(o => o.text) ?? []),
      ].join(' ').toLowerCase();
      if (!terms.every(t => hay.includes(t))) return false;
    }
    if (filterTopic === '__none__') {
      const topicIds = new Set(subjectTopics.map((t) => t.id));
      const hasValidTopic = (q.topicId && topicIds.has(q.topicId)) || (q.topicIds ?? []).some((id) => topicIds.has(id));
      if (hasValidTopic) return false;
    } else if (filterTopic && !questionBelongsToTopic(q, filterTopic)) return false;
    if (filterType && q.type !== filterType) return false;
    if (filterOrigin && q.origin !== filterOrigin) return false;
    // D3: Filter by author
    if (filterAuthor === '__mine__') { if (q.createdBy !== settings?.alias) return false; }
    else if (filterAuthor && q.createdBy !== filterAuthor) return false;
    if (filterText) {
      const text = filterText.toLowerCase();
      if (!q.prompt.toLowerCase().includes(text) && !(q.tags ?? []).join(' ').toLowerCase().includes(text))
        return false;
    }
    return true;
  });

  // ── Guardar PDF (drag drop o file input) ──────────────────────────────────
  const handlePdfFile = async (topic: Topic, file: File) => {
    if (!subjectId || file.type !== 'application/pdf') return;

    // Comprobar quota antes de subir
    const quota = await checkStorageQuota(file.size);
    if (!quota.ok) {
      setStorageAlert({
        msg: `Sin espacio para guardar el PDF (${(file.size / 1024 / 1024).toFixed(1)} MB), solo quedan ${(quota.availableBytes / 1024 / 1024).toFixed(0)} MB libres en el navegador.`,
        suggestFsa: isFsaSupported() && !quota.fsaConfigured,
      });
      return;
    }
    if (!quota.fsaConfigured && quota.percentUsed > 80) {
      setStorageAlert({
        msg: `Almacenamiento al ${Math.round(quota.percentUsed)}%. El PDF se guardará pero queda poco espacio.`,
        suggestFsa: isFsaSupported(),
      });
    }

    setUploading(topic.id);
    try {
      await Promise.all([
        savePdfBlob(subjectId, file.name, file),
        savePdfToServer(subject.name, file.name, file, topic.title),
      ]);
      await updateTopic(topic.id, { pdfFilename: file.name });
      await refreshPdfList();
    } finally {
      setUploading(null);
      setDraggingOver(null);
    }
  };

  // ── Abrir visor PDF ────────────────────────────────────────────────────────
  const openViewPdf = async (t: Topic) => {
    if (!t.pdfFilename || !subjectId) return;
    // Intentar blob URL (IndexedDB primero)
    let url = await getPdfBlobUrl(subjectId, t.pdfFilename);
    if (url) {
      activeObjectUrlRef.current = url;
    } else {
      // Fallback a recursos estáticos
      url = getPdfUrl(subject.name, t.pdfFilename);
    }
    setViewPdfUrl(url);
    setViewPdfTopic(t);
  };

  // ── Eliminar PDF de un tema ────────────────────────────────────────────────
  const removePdf = async (t: Topic) => {
    if (!subjectId || !t.pdfFilename) return;
    if (!confirm(`¿Quitar el PDF "${t.pdfFilename}" del tema? (También se borra del almacenamiento local)`)) return;
    await deleteStoredPdf(subjectId, t.pdfFilename);
    await updateTopic(t.id, { pdfFilename: undefined });
    await refreshPdfList();
  };

  // ── Topic modal ────────────────────────────────────────────────────────────
  const handleTopicSave = async () => {
    if (!topicTitle.trim() || !subjectId) return;
    if (editingTopic) {
      await updateTopic(editingTopic.id, { title: topicTitle });
    } else {
      await createTopic({ subjectId, title: topicTitle, order: subjectTopics.length });
    }
    setTopicModal(false);
    setTopicTitle('');
    setEditingTopic(null);
  };

  const handleQuestionSave = async (data: Omit<Question, 'id' | 'stats' | 'createdAt' | 'updatedAt' | 'contentHash'>) => {
    if (editingQuestion) {
      await updateQuestion(editingQuestion.id, changedFields(editingQuestion, data));
    } else {
      await createQuestion(data);
    }
    setQuestionModal(false);
    setEditingQuestion(null);
  };

  const openEditTopic = (t: Topic) => {
    setEditingTopic(t);
    setTopicTitle(t.title);
    setTopicModal(true);
  };

  const totalStats = subjectQuestions.reduce(
    (acc, q) => ({
      seen: acc.seen + q.stats.seen,
      correct: acc.correct + q.stats.correct,
      wrong: acc.wrong + q.stats.wrong,
    }),
    { seen: 0, correct: 0, wrong: 0 }
  );

  const subjectExams = exams.filter((e) => e.subjectId === subjectId);

  const topicNames = Object.fromEntries(subjectTopics.map((t) => [t.id, t.title])) as Record<string, string>;
  const authors = [...new Set(subjectQuestions.map((q) => q.createdBy).filter(Boolean))] as string[];
  const newChosen = proposed.added.find((c) => c.id === chosenId);
  const chosen = filteredQuestions.find((q) => q.id === chosenId) ?? filteredQuestions[0];
  const chosenChanges = chosen ? proposed.at('questions', chosen.id) : [];

  // Items for contribution pack export (optionally filtered to current user's questions)
  const contribItems = contribOnlyMine && settings?.alias
    ? filteredQuestions.filter((q) => q.createdBy === settings.alias)
    : filteredQuestions;

  const tabs = [
    { id: 'topics', label: 'Temas' },
    { id: 'questions', label: `Preguntas (${subjectQuestions.length})` },
    { id: 'practice', label: 'Practicar' },
    ...(hoard && StudyPlanPanel ? [{ id: 'plan', label: 'Plan' }] : []),
    { id: 'exams', label: `Exámenes (${subjectExams.length})` },
    { id: 'resources', label: 'Otros recursos' },
    { id: 'concepts', label: 'Conceptos clave' },
    ...(gptLinks.length > 0 ? [{ id: 'chatbots', label: 'Chatbots' }] : []),
    { id: 'ia', label: 'IA' },
  ];

  // B2: Reorder topics via drag & drop
  const handleTopicReorder = async (fromIdx: number, toIdx: number) => {
    if (fromIdx === toIdx) return;
    const reordered = [...subjectTopics];
    const [moved] = reordered.splice(fromIdx, 1);
    reordered.splice(toIdx, 0, moved);
    // Update order for all affected topics
    for (let i = 0; i < reordered.length; i++) {
      if (reordered[i].order !== i) {
        await updateTopic(reordered[i].id, { order: i });
      }
    }
    // Reload to reflect new order
    if (subjectId) await loadTopics(subjectId);
  };

  const handleStatsClick = () => {
    navigate(`/subject/${subjectId}/stats`);
  };

  const wide = tab === 'questions' || tab === 'topics';
  return (
    <div className="flex h-full flex-col">
      <header className="h-herr">
        <h1 ref={arrivedSubject ? setArrivalTarget : undefined} tabIndex={arrivedSubject ? -1 : undefined} className="nombre h-crece text-lg">
          <i className="h-canal" data-look="data" style={{ background: subject.color }} /><b className="font-semibold">{subject.name}</b></h1>
        <span className="sr-only" role="status">{announcement}</span>
        {hoard && <button type="button" className="h-btn" onClick={() => navigate(`/subject/${subjectId}/notebook`)}>Cuaderno</button>}
        {hoard && <button type="button" className="h-btn solo-ancho" data-testid="subject-oral" onClick={() => navigate(`/oral/${subjectId}`)}>Repaso oral</button>}
        <button type="button" className="h-btn solo-ancho" onClick={handleStatsClick}>Estadísticas</button>
        <MenuButton label="Más acciones" items={() => [
          ...(hoard ? [{ label: 'Repaso oral', onSelect: () => navigate(`/oral/${subjectId}`) }, { label: 'Enseñarme un documento', onSelect: () => navigate(`/subject/${subjectId}/notebook?tab=lessons`) }] : []),
          { label: 'Tarjetas', onSelect: () => navigate(`/flashcard/${subjectId}`) },
          { label: 'Estadísticas', onSelect: handleStatsClick },
          { label: 'Copiar enlace a esta pestaña', onSelect: () => void navigator.clipboard.writeText(`${window.location.origin}${window.location.pathname}#/subject/${subjectId}?tab=${tab}`) },
          ...(hoard && subjectId ? [{ label: 'Copiar dirección de familia', onSelect: () => void navigator.clipboard.writeText(familyAddress('subject', serverIdFor('subject', subjectId))) }] : []),
        ]} />
      </header>
      <Tabs tabs={tabs} active={tab} onChange={(id) => setTab(id as TabId)} />
      <ProposalsBar changes={proposed} origins={origins.list} />

      <div className={wide ? 'flex min-h-0 flex-1 flex-col' : 'h-rueda px-3 py-3'}>
      <div className={wide ? 'contents' : 'max-w-5xl'}>

        {/* TEMAS */}
        {tab === 'topics' && (
          <div className="h-rueda">
            {subjectTopics.length === 0 ? (
              <EmptyState title="No hay temas" action={<Button onClick={() => { setEditingTopic(null); setTopicTitle(''); setTopicModal(true); }}>Nuevo tema</Button>} />
            ) : (
              <table className="h-tabla tabla-fija temas">
                <colgroup><col style={{ width: 30 }} /><col /><col style={{ width: 92 }} /><col className="solo-ancho" style={{ width: 92 }} /><col className="solo-ancho" style={{ width: 150 }} /><col className="solo-ancho" style={{ width: 300 }} /><col style={{ width: 44 }} /></colgroup>
                <thead><tr><th /><th>Tema</th><th className="h-num">Preguntas</th><th className="h-num solo-ancho">Vistas</th><th className="solo-ancho">Acierto</th><th className="solo-ancho">PDF</th>
                  <th><button type="button" aria-label="Nuevo tema" title="Nuevo tema" onClick={() => { setEditingTopic(null); setTopicTitle(''); setTopicModal(true); }}><Icon n="plus" /></button></th></tr></thead>
                <tbody>
                  {subjectTopics.map((t, tIdx) => {
                    const qs = subjectQuestions.filter((q) => questionBelongsToTopic(q, t.id));
                    const seen = qs.reduce((n, q) => n + q.stats.seen, 0);
                    const good = qs.reduce((n, q) => n + q.stats.correct, 0);
                    const over = draggingOver === t.id || (reorderOverIdx === tIdx && reorderDragIdx !== tIdx);
                    const show = () => { setFilterTopic(t.id); setTab('questions'); };
                    return (
                      <tr key={t.id} ref={arrivedItem === t.id ? setArrivalTarget : undefined} tabIndex={0} aria-selected={over || undefined}
                        onDoubleClick={show} onKeyDown={(e) => { if (e.key === 'Enter' && e.target === e.currentTarget) show(); }}
                        onDragOver={(e) => { e.preventDefault(); if (reorderDragIdx != null) setReorderOverIdx(tIdx); else setDraggingOver(t.id); }}
                        onDragLeave={() => { if (reorderDragIdx != null) setReorderOverIdx(null); else setDraggingOver(null); }}
                        onDrop={(e) => {
                          e.preventDefault();
                          if (reorderDragIdx != null) { void handleTopicReorder(reorderDragIdx, tIdx); setReorderDragIdx(null); setReorderOverIdx(null); return; }
                          const file = e.dataTransfer.files[0];
                          if (file) void handlePdfFile(t, file); else setDraggingOver(null);
                        }}>
                        <td><span draggable className="tirador" title="Arrastra para cambiar el orden"
                          onDragStart={(e) => { setReorderDragIdx(tIdx); e.dataTransfer.effectAllowed = 'move'; }} onDragEnd={() => { setReorderDragIdx(null); setReorderOverIdx(null); }}><Icon n="grip" /></span></td>
                        <td><button type="button" className="enlace" onClick={show}><Marked text={t.title} changes={proposed.at('topics', t.id)} /></button></td>
                        <td className="h-num">{qs.length}</td>
                        <td className="h-num solo-ancho text-ink-300">{qs.filter((q) => q.stats.seen > 0).length}</td>
                        <td className="solo-ancho">{seen ? <span className="medida"><span className="h-prog h-neutro" style={{ '--v': good / seen } as React.CSSProperties} />{Math.round((100 * good) / seen)} %</span> : <span className="text-ink-500">Sin ver</span>}</td>
                        <td className="solo-ancho">
                          {uploading === t.id ? <span role="status">Guardando el PDF</span> : t.pdfFilename ? (
                            <span className="flex items-center gap-1">
                              <button type="button" className="enlace h-crece truncate text-ink-300" title={t.pdfFilename} onClick={() => openViewPdf(t)}>{t.pdfFilename}</button>
                              <button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => navigate(`/subject/${subjectId}/listen/${t.id}`)}>Escuchar <WavStatusIcon topicId={t.id} synthesisJobs={synthesisJobs} /></button>
                            </span>
                          ) : (
                            <label className="enlace text-ink-500">{draggingOver === t.id ? 'Suelta el PDF' : 'Añadir PDF'}
                              <input type="file" accept="application/pdf" className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; if (f) void handlePdfFile(t, f); e.target.value = ''; }} /></label>
                          )}
                        </td>
                        <td><MenuButton label={`Acciones de ${t.title}`} className="h-btn h-btn-0 h-btn-s h-btn-i" items={() => [
                          { label: 'Ver preguntas', hint: 'Intro', onSelect: show },
                          { label: 'Lectura rápida', onSelect: () => navigate(`/subject/${subjectId}/read/${t.id}`) },
                          ...(t.pdfFilename ? [{ label: 'Ver PDF', onSelect: () => void openViewPdf(t) }, { label: 'Escuchar', onSelect: () => navigate(`/subject/${subjectId}/listen/${t.id}`) }] : []),
                          { label: t.pdfFilename ? 'Cambiar PDF' : 'Añadir PDF', onSelect: () => pickPdf((f) => void handlePdfFile(t, f)) },
                          ...(t.pdfFilename ? [{ label: 'Quitar PDF', onSelect: () => void removePdf(t) }] : []),
                          { label: 'Cambiar nombre', onSelect: () => openEditTopic(t) },
                          ...(tIdx > 0 ? [{ label: 'Subir', onSelect: () => void handleTopicReorder(tIdx, tIdx - 1) }] : []),
                          ...(tIdx < subjectTopics.length - 1 ? [{ label: 'Bajar', onSelect: () => void handleTopicReorder(tIdx, tIdx + 1) }] : []),
                          { label: '', separator: true },
                          { label: 'Eliminar', danger: true, onSelect: () => { if (confirm(`¿Eliminar «${t.title}» y sus preguntas?`)) void deleteTopic(t.id); } },
                        ]} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
            <OriginsList origins={origins} onLooked={looked} />
          </div>
        )}

        {/* PREGUNTAS */}
        {tab === 'questions' && (
          <div className="con-ficha min-h-0 flex-1">
            <div className="relative flex min-h-0 min-w-0 flex-col">
              <div className="h-herr">
                <input type="search" className="h-campo max-w-[220px]" value={searchText} onChange={(e) => setSearchText(e.target.value)} placeholder="Buscar" aria-label="Buscar en las preguntas" />
                <select className="h-sel solo-ancho max-w-[180px]" aria-label="Tema" value={filterTopic} onChange={(e) => setFilterTopic(e.target.value)}>
                  <option value="">Todos los temas</option><option value="__none__">Sin tema</option>{subjectTopics.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}</select>
                <select className="h-sel solo-ancho max-w-[130px]" aria-label="Tipo" value={filterType} onChange={(e) => setFilterType(e.target.value)}>
                  <option value="">Todos los tipos</option>{Object.entries(TYPE_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
                <MenuButton label="Más filtros" className={`h-btn h-btn-0 ${filterOrigin || filterAuthor ? 'text-aviso' : ''}`} items={() => [
                  ...[['', 'Todos los orígenes'], ['test', 'Test o práctica'], ['examen_anterior', 'Examen anterior'], ['clase', 'Clase'], ['alumno', 'Alumno']].map(([v, l]) => ({ label: l, hint: filterOrigin === v ? 'elegido' : '', onSelect: () => setFilterOrigin(v) })),
                  ...(authors.length ? [{ label: '', separator: true }, { label: 'Todos los autores', hint: filterAuthor === '' ? 'elegido' : '', onSelect: () => setFilterAuthor('') }, { label: 'Mis preguntas', hint: filterAuthor === '__mine__' ? 'elegido' : '', onSelect: () => setFilterAuthor('__mine__') }, ...authors.map((x) => ({ label: x, hint: filterAuthor === x ? 'elegido' : '', onSelect: () => setFilterAuthor(x) }))] : []),
                ]}>{filterOrigin || filterAuthor ? 'Filtrado' : 'Filtros'}</MenuButton>
                <span className="h-crece" />
                <MenuButton label="Más acciones" items={() => [
                  { label: 'Nueva página de estudio', onSelect: () => setPageModal(true) },
                  { label: selectMode ? 'Dejar de elegir' : 'Elegir varias', onSelect: () => { setSelectMode(!selectMode); setSelectedIds(new Set()); setBulkTopicId(''); setBulkTag(''); } },
                  ...(origins.list.length ? [{ label: originsCopy().look, disabled: origins.busy, onSelect: () => void origins.look().then(looked) }] : []),
                  { label: '', separator: true },
                  { label: 'Importar pack', onSelect: () => packInput.current?.click() },
                  { label: `Exportar pack (${contribItems.length})`, disabled: !filteredQuestions.length, onSelect: () => setContribExportOpen(true) },
                  { label: 'Exportar solo las mías', hint: contribOnlyMine ? 'sí' : 'no', onSelect: () => setContribOnlyMine(!contribOnlyMine) },
                  { label: 'Exportar PDF', disabled: !filteredQuestions.length, onSelect: () => setPdfExportOpen(true) },
                  { label: 'Exportar a Anki', disabled: !filteredQuestions.length, onSelect: () => setAnkiExportOpen(true) },
                ]} />
                <input ref={packInput} type="file" accept=".json" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={handleSubjectPackFile} />
                <button type="button" className="h-btn" onClick={() => { setEditingQuestion(null); setQuestionModal(true); }}><Icon n="plus" /><span className="solo-ancho">Nueva pregunta</span></button>
              </div>
              <div className="h-rueda">
                {subjectQuestions.length === 0 && proposed.added.length === 0 ? (
                  <EmptyState title="No hay preguntas" action={<Button onClick={() => { setEditingQuestion(null); setQuestionModal(true); }}>Nueva pregunta</Button>} />
                ) : filteredQuestions.length === 0 && proposed.added.length === 0 ? (
                  <EmptyState title="Ninguna pregunta con esos filtros" action={<button type="button" className="h-btn" onClick={() => { setSearchText(''); setFilterTopic(''); setFilterType(''); setFilterOrigin(''); setFilterText(''); setFilterAuthor(''); }}>Quitar los filtros</button>} />
                ) : (
                  <table className="h-tabla tabla-fija preguntas">
                    <colgroup>{selectMode && <col style={{ width: 34 }} />}<col /><col className="solo-ancho" style={{ width: 190 }} /><col style={{ width: 104 }} /><col className="solo-ancho" style={{ width: 82 }} /><col className="solo-ancho" style={{ width: 96 }} /></colgroup>
                    <thead><tr>{selectMode && <th><input type="checkbox" className="h-cas" aria-label="Elegir todas" checked={selectedIds.size > 0 && selectedIds.size === filteredQuestions.length} onChange={(e) => setSelectedIds(e.target.checked ? new Set(filteredQuestions.map((q) => q.id)) : new Set())} /></th>}
                      <th>Pregunta</th><th className="solo-ancho">Tema</th><th>Tipo</th><th className="h-num solo-ancho">Acierto</th><th className="solo-ancho">Repaso</th></tr></thead>
                    <tbody>
                      {proposed.added.map((c) => {
                        const q = c.after as Question;
                        return (
                          <tr key={c.id} tabIndex={0} aria-selected={chosenId === c.id} data-estado="nueva" onClick={() => { setChosenId(c.id); proposed.select(c); }}>
                            {selectMode && <td />}<td><ins>{q.prompt}</ins></td><td className="solo-ancho text-ink-300">{topicNames[q.topicId] ?? ''}</td><td className="text-ink-300">{TYPE_LABEL[q.type]}</td><td className="solo-ancho" /><td className="solo-ancho"><span className="h-ins h-ins-on">Nueva</span></td>
                          </tr>
                        );
                      })}
                      {filteredQuestions.map((q) => {
                        const change = proposed.at('questions', q.id);
                        const gone = change.some((c) => c.op === 'delete' && c.path.split('/').length === 2);
                        const next = q.stats.nextReviewAt;
                        const pick = () => { if (selectMode) { setSelectedIds((prev) => { const all = new Set(prev); if (!all.delete(q.id)) all.add(q.id); return all; }); return; } setChosenId(q.id); if (change[0]) proposed.select(change[0]); if (matchMedia('(max-width:760px)').matches) setPreviewQuestion(q); };
                        return (
                          <tr key={q.id} tabIndex={0} aria-selected={selectMode ? selectedIds.has(q.id) : chosen?.id === q.id} data-estado={gone ? 'fuera' : change.length ? 'cambia' : undefined} {...hoardThing('question', q.id, q.prompt.slice(0, 120))}
                            onClick={pick} onDoubleClick={() => { setEditingQuestion(q); setQuestionModal(true); }}
                            onKeyDown={(e) => {
                              const row = e.currentTarget;
                              if (e.key === 'Enter') { setEditingQuestion(q); setQuestionModal(true); }
                              const to = (e.key === 'ArrowDown' ? row.nextElementSibling : e.key === 'ArrowUp' ? row.previousElementSibling : null) as HTMLElement | null;
                              if (to) { e.preventDefault(); to.focus(); if (!selectMode) to.click(); }
                            }}>
                            {selectMode && <td><input type="checkbox" className="h-cas" checked={selectedIds.has(q.id)} readOnly tabIndex={-1} aria-label="Elegida" /></td>}
                            <td>{gone ? <del>{q.prompt}</del> : <Marked text={q.prompt} changes={change.filter((c) => c.path.endsWith('/prompt'))} />}{q.starred && <Icon n="star" fill size={12} className="ml-1.5 inline text-aviso" />}{q.notes && <Icon n="note" size={12} className="ml-1.5 inline text-ink-500" />}</td>
                            <td className="solo-ancho text-ink-300">{topicNames[q.topicId] ?? <span className="text-aviso">Sin tema</span>}</td>
                            <td className="text-ink-300">{TYPE_LABEL[q.type]}</td>
                            <td className="h-num solo-ancho">{q.stats.seen ? `${Math.round((100 * q.stats.correct) / q.stats.seen)} %` : <span className="text-ink-500">sin ver</span>}</td>
                            <td className="solo-ancho">{gone ? <span className="h-ins h-ins-on">Se quita</span> : change.length ? <span className="h-ins h-ins-on">Cambia</span> : next ? <span className={next.slice(0, 10) <= localDay() ? '' : 'text-ink-500'}>{next.slice(0, 10) <= localDay() ? 'hoy' : dayText(next)}</span> : ''}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              </div>
              {selectMode && selectedIds.size > 0 && (
                <div className="flotante"><div className="h-flot h-suelto" role="toolbar" aria-label="Elegidas"><b>{selectedIds.size} {selectedIds.size === 1 ? 'pregunta' : 'preguntas'}</b>
                <div className="flex flex-wrap items-center gap-1">
                  {/* Export pack */}
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={async () => {
                      try {
                        const pack = await exportContributionPackByIds(settings.alias ?? '', [...selectedIds]);
                        downloadJSON(pack, `contribution-selection-${new Date().toISOString().slice(0, 10)}.json`);
                        setSelectMode(false);
                        setSelectedIds(new Set());
                      } catch (err) {
                        alert('Error al exportar: ' + String(err));
                      }
                    }}
                  >
                    Exportar pack
                  </Button>
                  {/* Bulk delete */}
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={async () => {
                      if (!confirm(`¿Eliminar las ${selectedIds.size} preguntas seleccionadas? Esta acción no se puede deshacer.`)) return;
                      for (const id of selectedIds) {
                        await deleteQuestion(id);
                      }
                      setSelectMode(false);
                      setSelectedIds(new Set());
                    }}
                  >
                    <span className="text-rose-400">Borrar ({selectedIds.size})</span>
                  </Button>
                  {/* Bulk assign topic */}
                  <select
                    value={bulkTopicId}
                    onChange={(e) => setBulkTopicId(e.target.value)}
                    className="h-sel w-36"
                  >
                    <option value="">Asignar tema…</option>
                    {subjectTopics.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
                  </select>
                  {bulkTopicId && (
                    <Button
                      size="sm"
                      onClick={async () => {
                        for (const id of selectedIds) {
                          await updateQuestion(id, { topicId: bulkTopicId });
                        }
                        setBulkTopicId('');
                        setSelectMode(false);
                        setSelectedIds(new Set());
                      }}
                    >
                      Asignar
                    </Button>
                  )}
                  {/* Bulk add tag */}
                  <input
                    type="text"
                    value={bulkTag}
                    onChange={(e) => setBulkTag(e.target.value)}
                    placeholder="Añadir etiqueta"
                    className="h-campo w-32"
                    onKeyDown={async (e) => {
                      if (e.key === 'Enter' && bulkTag.trim()) {
                        const tag = bulkTag.trim();
                        for (const id of selectedIds) {
                          const q = subjectQuestions.find((q) => q.id === id);
                          if (q) await updateQuestion(id, { tags: [...new Set([...(q.tags ?? []), tag])] });
                        }
                        setBulkTag('');
                        setSelectMode(false);
                        setSelectedIds(new Set());
                      }
                    }}
                  />
                  {bulkTag.trim() && (
                    <Button
                      size="sm"
                      onClick={async () => {
                        const tag = bulkTag.trim();
                        for (const id of selectedIds) {
                          const q = subjectQuestions.find((q) => q.id === id);
                          if (q) await updateQuestion(id, { tags: [...new Set([...(q.tags ?? []), tag])] });
                        }
                        setBulkTag('');
                        setSelectMode(false);
                        setSelectedIds(new Set());
                      }}
                    >
                      Tag
                    </Button>
                  )}
                </div>
                </div></div>
              )}
            </div>
            <aside className="ficha h-panel">
              {newChosen ? (
                <><div className="h-panel-cab"><span className="h-crece">Pregunta nueva</span><span className="h-ins h-ins-on">Propuesta</span></div>
                  <Decide list={[newChosen]} changes={proposed} />
                  <div className="ficha-cuerpo"><QuestionPreviewContent question={newChosen.after as Question} /></div></>
              ) : chosen && (
                <>
                  <div className="h-panel-cab"><span className="h-crece">{TYPE_LABEL[chosen.type]}</span><Difficulty level={chosen.difficulty} />
                    <button type="button" className="h-btn h-btn-0 h-btn-s h-btn-i" aria-pressed={!!chosen.starred} aria-label="Marcar como difícil" title="Marcar como difícil" onClick={() => void updateQuestion(chosen.id, { starred: !chosen.starred })}><Icon n="star" fill={!!chosen.starred} /></button>
                    <MenuButton label="Acciones de la pregunta" className="h-btn h-btn-0 h-btn-s h-btn-i" items={() => [
                      { label: 'Duplicar', onSelect: () => void duplicateQuestion(chosen.id) },
                      ...(hoard ? [{ label: 'Copiar dirección de familia', onSelect: () => void navigator.clipboard.writeText(familyAddress('question', serverIdFor('question', chosen.id))) }] : []),
                      { label: 'Eliminar', danger: true, onSelect: () => { if (confirm('¿Eliminar la pregunta?')) void deleteQuestion(chosen.id); } }]} />
                    <button type="button" className="h-btn h-btn-s" onClick={() => { setEditingQuestion(chosen); setQuestionModal(true); }}>Editar</button></div>
                  {chosenChanges.length > 0 && <><Decide list={chosenChanges} changes={proposed} /><div className="px-3"><QuestionChanges question={chosen} list={chosenChanges} topics={topicNames} /></div></>}
                  <div className="ficha-cuerpo">
                    <div className="mb-2 text-xs text-ink-500">{[topicNames[chosen.topicId], ...(chosen.topicIds ?? []).filter((id) => id !== chosen.topicId).map((id) => topicNames[id])].filter(Boolean).join(', ') || (
                      <select className="h-sel" aria-label="Asignar tema" defaultValue="" onChange={(e) => { if (e.target.value) void updateQuestion(chosen.id, { topicId: e.target.value }); }}><option value="" disabled>Asignar tema</option>{subjectTopics.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}</select>)}</div>
                    <QuestionPreviewContent key={chosen.id} question={chosen} skip={chosenChanges.map((c) => c.path.split('/')[2]).filter(Boolean)} onExplanationGenerated={() => { if (subjectId) void loadQuestions(subjectId); }} />
                    <dl className="datos">
                      <div><dt>Resultado</dt><dd><StatsSummary seen={chosen.stats.seen} correct={chosen.stats.correct} wrong={chosen.stats.wrong} /></dd></div>
                      {(origins.of(chosen.id) || chosen.sourceRef) && <div><dt>Sale de</dt><dd>{origins.of(chosen.id) ? <OriginName origin={origins.of(chosen.id)!} /> : sourceRefLabel(chosen.sourceRef!)}</dd></div>}
                      {chosen.origin && <div><dt>Origen</dt><dd>{ORIGIN_LABELS[chosen.origin]}</dd></div>}
                      {chosen.createdBy && <div><dt>Autor</dt><dd>{chosen.createdBy}</dd></div>}
                      {(chosen.tags ?? []).length > 0 && <div><dt>Etiquetas</dt><dd>{chosen.tags!.join(', ')}</dd></div>}
                      {chosen.notes && <div><dt>Nota</dt><dd>{chosen.notes}</dd></div>}
                    </dl>
                  </div>
                </>
              )}
            </aside>
          </div>
        )}

        {/* PDF Export modal for questions */}
        <PdfExportModal
          open={pdfExportOpen}
          onClose={() => { setPdfExportOpen(false); setPdfOriginFilter(''); }}
          title="Exportar preguntas como PDF"
          items={pdfOriginFilter ? filteredQuestions.filter((q) => q.origin === pdfOriginFilter) : filteredQuestions}
          getId={(q) => q.id}
          groupBy={(q) => TYPE_LABELS_MAP[q.type] ?? q.type}
          groupOrder={['Test', 'Desarrollo', 'Completar', 'Práctico']}
          renderFilters={() => (
            <div>
              <p className="text-xs font-medium text-ink-400 mb-1.5">Filtrar por origen</p>
              <div className="flex flex-wrap gap-1.5">
                {[
                  { value: '', label: 'Todos' },
                  { value: 'test', label: 'Test / Práctica' },
                  { value: 'examen_anterior', label: 'Examen anterior' },
                  { value: 'clase', label: 'Clase' },
                  { value: 'alumno', label: 'Alumno' },
                ].map(({ value, label }) => {
                  const active = pdfOriginFilter === value;
                  const count = value
                    ? filteredQuestions.filter((q) => q.origin === value).length
                    : filteredQuestions.length;
                  return (
                    <button
                      key={value}
                      onClick={() => setPdfOriginFilter(value)}
                      className={`px-2.5 py-1 rounded-lg text-xs border transition-all ${
                        active
                          ? 'bg-ink-600 border-amber-500/40 text-amber-300'
                          : 'bg-ink-800 border-ink-700 text-ink-400 hover:border-ink-500'
                      }`}
                    >
                      {label} <span className="opacity-60">({count})</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          renderItem={(q) => {
            const topic = subjectTopics.find((t) => t.id === q.topicId);
            return (
              <div>
                <div className="flex items-center gap-2">
                  <TypeBadge type={q.type} />
                  {topic && <span className="text-xs text-ink-500">{topic.title}</span>}
                  {q.origin && <span className="text-dato text-ink-500 bg-ink-800 px-1.5 py-0.5 rounded">{ORIGIN_LABELS[q.origin]}</span>}
                </div>
                <p className="text-xs text-ink-200 mt-0.5 line-clamp-2">{q.prompt}</p>
              </div>
            );
          }}
          onExport={async (selIds) => {
            const exportQuestions = pdfOriginFilter
              ? filteredQuestions.filter((q) => q.origin === pdfOriginFilter)
              : filteredQuestions;
            const blob = await generateQuestionsPDF(
              exportQuestions,
              subjectTopics,
              subject?.name ?? '',
              selIds,
            );
            downloadBlob(blob, `preguntas-${subject?.name ?? 'export'}.pdf`);
          }}
        />

        {/* Contribution Pack Export modal */}
        <PdfExportModal
          open={contribExportOpen}
          onClose={() => setContribExportOpen(false)}
          title={`Exportar Contribution Pack${contribOnlyMine && settings?.alias ? ` · solo de "${settings.alias}"` : ''}`}
          items={contribItems}
          getId={(q) => q.id}
          groupBy={(q) => subjectTopics.find((t) => t.id === q.topicId)?.title ?? 'Sin tema'}
          groupOrder={subjectTopics.map((t) => t.title)}
          renderItem={(q) => {
            const topic = subjectTopics.find((t) => t.id === q.topicId);
            return (
              <div>
                <div className="flex items-center gap-2">
                  <TypeBadge type={q.type} />
                  {topic && <span className="text-xs text-ink-500">{topic.title}</span>}
                  {q.createdBy && <span className="text-xs text-ink-600 italic">by {q.createdBy}</span>}
                </div>
                <p className="text-xs text-ink-200 mt-0.5 line-clamp-2">{q.prompt}</p>
              </div>
            );
          }}
          onExport={async (selIds) => {
            const date = new Date().toISOString().slice(0, 10);
            const pack = await exportContributionPackByIds(settings?.alias ?? '', [...selIds]);
            downloadJSON(pack, `contribution-${settings?.alias || 'pack'}-${subject?.name?.slice(0, 20).replace(/\s+/g, '-') ?? 'subject'}-${date}.json`);
          }}
        />

        {/* Anki Export modal */}
        <PdfExportModal
          open={ankiExportOpen}
          onClose={() => setAnkiExportOpen(false)}
          title="Exportar para Anki (.txt TSV)"
          items={filteredQuestions}
          getId={(q) => q.id}
          groupBy={(q) => subjectTopics.find((t) => t.id === q.topicId)?.title ?? 'Sin tema'}
          groupOrder={subjectTopics.map((t) => t.title)}
          renderItem={(q) => {
            const topic = subjectTopics.find((t) => t.id === q.topicId);
            return (
              <div>
                <div className="flex items-center gap-2">
                  <TypeBadge type={q.type} />
                  {topic && <span className="text-xs text-ink-500">{topic.title}</span>}
                </div>
                <p className="text-xs text-ink-200 mt-0.5 line-clamp-2">{q.prompt}</p>
              </div>
            );
          }}
          onExport={async (selIds) => {
            const content = exportToAnkiTsv(filteredQuestions, subjectTopics, subject?.name ?? 'ExamCoach', selIds);
            downloadAnkiFile(content, `anki-${subject?.name?.replace(/\s+/g, '-') ?? 'export'}.txt`);
          }}
        />

        {/* Subject-level contribution pack import modal */}
        {subjectPackPreview && (
          <Modal
            open={!!subjectPackPreview}
            onClose={() => { setSubjectPackPreview(null); setSubjectImportMsg(''); }}
            title="Vista previa del Contribution Pack"
            size="lg"
          >
            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex-1">
                    <p className="text-sm text-ink-500">Autor</p>
                    <p className="text-base text-ink-100 font-medium">{subjectPackPreview.createdBy}</p>
                  </div>
                  <div className="flex-1">
                    <p className="text-sm text-ink-500">Exportado</p>
                    <p className="text-base text-ink-100 font-medium">
                      {new Date(subjectPackPreview.exportedAt).toLocaleDateString('es-ES')}
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <Card className="text-center py-3">
                    <p className="text-2xl font-display text-amber-400">{subjectPackPreview.topicsCount}</p>
                    <p className="text-xs text-ink-500 mt-1">Temas</p>
                  </Card>
                  <Card className="text-center py-3">
                    <p className="text-2xl font-display text-sage-400">{subjectPackPreview.questionsCount}</p>
                    <p className="text-xs text-ink-500 mt-1">Total preguntas</p>
                  </Card>
                  <Card className="text-center py-3 border-sage-600/30">
                    <p className="text-2xl font-display text-sage-300">{subjectPackPreview.newQuestionsCount}</p>
                    <p className="text-xs text-ink-500 mt-1">Nuevas</p>
                  </Card>
                </div>

                {subjectPackPreview.alreadyImported && (
                  <div className="bg-ink-600 border border-amber-500/20 rounded-lg p-3">
                    <p className="text-sm text-amber-400">
                      Este pack ya fue importado previamente.
                    </p>
                  </div>
                )}

                {/* Detailed per-topic breakdown table */}
                {subjectPackPreview.rows && subjectPackPreview.rows.length > 0 && (
                  <div>
                    <p className="text-sm text-ink-500 mb-2">Desglose por tema</p>
                    <div className="overflow-x-auto max-h-48 overflow-y-auto">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-ink-700 text-ink-500 text-left">
                            <th className="pb-1.5 font-normal">Asignatura</th>
                            <th className="pb-1.5 font-normal">Tema</th>
                            <th className="pb-1.5 font-normal text-center">Preguntas</th>
                            <th className="pb-1.5 font-normal text-center">Nuevas</th>
                          </tr>
                        </thead>
                        <tbody>
                          {subjectPackPreview.rows.map((r: any, i: number) => (
                            <tr key={i} className="border-b border-ink-800 last:border-0">
                              <td className="py-1.5 text-ink-300">{r.subjectName}</td>
                              <td className="py-1.5 text-ink-300">{r.topicName}</td>
                              <td className="py-1.5 text-center text-ink-400">{r.questionsCount}</td>
                              <td className="py-1.5 text-center text-sage-400 font-medium">{r.newCount}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Clickable question list with preview */}
                {subjectPackPreview.questionsSampleFull.length > 0 && (
                  <div>
                    <p className="text-sm text-ink-500 mb-2">
                      Preguntas nuevas ({subjectPackPreview.questionsSampleFull.length})
                    </p>
                    <div className="flex flex-col gap-2 max-h-72 overflow-y-auto pr-1">
                      {subjectPackPreview.questionsSampleFull.map((q, i) => (
                        <button
                          key={q.id ?? i}
                          onClick={() => setSubjectPreviewSampleQuestion(q)}
                          className="w-full text-left group flex items-start gap-3 p-3 bg-ink-800 rounded-lg border border-ink-700 hover:border-ink-500 hover:bg-ink-750 transition-all duration-150 cursor-pointer"
                        >
                          <TypeBadge type={q.type} />
                          <span className="text-xs text-ink-300 group-hover:text-ink-100 transition-colors line-clamp-2 flex-1">
                            {q.prompt.replace(/[#*`]/g, '').trim()}
                          </span>
                          <span className="text-ink-600 group-hover:text-ink-400 text-xs flex-shrink-0 mt-0.5">›</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {subjectImportMsg && (
                <p className={`text-xs ${subjectImportMsg.startsWith('Error') ? 'text-rose-400' : 'text-sage-400'}`}>
                  {subjectImportMsg}
                </p>
              )}

              <div className="flex justify-end gap-3 pt-4 border-t border-ink-800">
                <Button variant="ghost" onClick={() => { setSubjectPackPreview(null); setSubjectImportMsg(''); }}>
                  Cancelar
                </Button>
                <Button
                  disabled={subjectImporting || subjectPackPreview.newQuestionsCount === 0}
                  onClick={async () => {
                    setSubjectImporting(true);
                    try {
                      const result = await importContributionPack(subjectPackPreview.rawPack, undefined, subjectId);
                      if (result.alreadyImported) {
                        setSubjectImportMsg('ℹ Este pack ya fue importado anteriormente');
                      } else if (result.errors.length > 0) {
                        setSubjectImportMsg('Error: ' + result.errors[0]);
                      } else {
                        setSubjectImportMsg(`${result.newQuestions} preguntas importadas`);
                        if (subjectId) await loadQuestions(subjectId);
                        setTimeout(() => { setSubjectPackPreview(null); setSubjectImportMsg(''); }, 1800);
                      }
                    } catch (err) {
                      setSubjectImportMsg('Error: ' + String(err));
                    } finally {
                      setSubjectImporting(false);
                    }
                  }}
                >
                  {subjectImporting ? 'Importando...' : subjectPackPreview.newQuestionsCount > 0
                    ? `Importar ${subjectPackPreview.newQuestionsCount} preguntas nuevas`
                    : 'Sin preguntas nuevas'}
                </Button>
              </div>
            </div>
          </Modal>
        )}

        {/* Modal preview pregunta individual (desde contribution pack en subject) */}
        {subjectPreviewSampleQuestion && (
          <Modal
            open={!!subjectPreviewSampleQuestion}
            onClose={() => setSubjectPreviewSampleQuestion(null)}
            title={subjectPreviewSampleQuestion.prompt.replace(/[#*`]/g, '').trim().slice(0, 60) + (subjectPreviewSampleQuestion.prompt.length > 60 ? '...' : '')}
            size="lg"
          >
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-2 flex-wrap">
                <TypeBadge type={subjectPreviewSampleQuestion.type} />
                {subjectPreviewSampleQuestion.difficulty && (
                  <span className="text-xs text-ink-500">{`${subjectPreviewSampleQuestion.difficulty}/5`}</span>
                )}
              </div>
              <QuestionPreviewContent question={subjectPreviewSampleQuestion} />
              <div className="flex justify-end pt-2 border-t border-ink-800">
                <Button size="sm" variant="ghost" onClick={() => setSubjectPreviewSampleQuestion(null)}>
                  Cerrar
                </Button>
              </div>
            </div>
          </Modal>
        )}

        {/* PRACTICAR */}
        {tab === 'practice' && (
          <PracticeConfig subjectId={subjectId!} topics={subjectTopics} questions={subjectQuestions} defaultTopicId={filterTopic} autostart={autostart} />
        )}

        {/* PLAN DE ESTUDIO */}
        {tab === 'plan' && hoard && StudyPlanPanel && subjectId && (
          <Suspense fallback={<p className="text-sm text-ink-500">Cargando…</p>}>
            <StudyPlanPanel subjectId={subjectId} examDate={subject?.examDate} />
          </Suspense>
        )}

        {/* EXÁMENES */}
        {tab === 'exams' && subjectId && (
          <ExamsTab
            subjectId={subjectId}
            exams={subjectExams}
            arrivedId={arrivedItem}
            questions={subjectQuestions}
            topics={subjectTopics}
            onCreate={createExam}
            onUpdate={updateExam}
            onDelete={deleteExam}
            onDuplicate={duplicateExam}
          />
        )}

        {/* OTROS RECURSOS */}
        {tab === 'resources' && (
          <ResourcesTab
            subject={subject}
            subjectId={subjectId!}
            resources={resources}
            loading={resourcesLoading}
            dbFiles={resourceDbFiles}
            onUpload={handleResourceUpload}
            onDelete={handleResourceDelete}
            synthesisJobs={synthesisJobs}
          />
        )}

        {tab === 'concepts' && (
          <KeyConceptsTab
            subjectId={subjectId!}
            concepts={keyConcepts}
            arrivedId={arrivedItem}
            topics={subjectTopics}
            onCreate={async (data) => {
              await createKeyConcept({ subjectId: subjectId!, ...data });
            }}
            onUpdate={updateKeyConcept}
            onDelete={deleteKeyConcept}
            onReload={async () => { await loadKeyConcepts(subjectId!); }}
          />
        )}

        {tab === 'chatbots' && (
          <div className="tramo">
            {gptLinks.map((link, i) => (
              <a key={i} className="linea pulsable" href={link.url} target="_blank" rel="noopener noreferrer">
                <span className="h-crece"><b>{link.name}</b>{link.description && <span className="text-ink-400">{'  '}{link.description}</span>}</span>
                <Icon n="out" />
              </a>
            ))}
          </div>
        )}

        {tab === 'ia' && subject && (
          <AIExtractionTab subject={subject} topics={subjectTopics} />
        )}
      </div></div>

      {/* Modal ver PDF */}
      <Modal
        open={!!viewPdfTopic && !!viewPdfUrl}
        onClose={() => setViewPdfTopic(null)}
        title={`${viewPdfTopic?.title ?? ''} — ${viewPdfTopic?.pdfFilename ?? ''}`}
        size="xl"
      >
        {viewPdfUrl && (
          <div className="h-[78vh]">
            <PdfViewer
              ref={topicPdfViewerRef}
              pdfList={[viewPdfTopic?.pdfFilename ?? '']}
              getPdfUrl={() => viewPdfUrl}
              initialPage={1}
              onTextSelected={(text) => {
                setPdfSelectedText(text);
                setCreateFromPdf(true);
              }}
            />
          </div>
        )}
      </Modal>

      {/* Modal editar tema */}
      <Modal open={topicModal} onClose={() => setTopicModal(false)} title={editingTopic ? 'Editar tema' : 'Nuevo tema'}>
        <div className="flex flex-col gap-4">
          <Input label="Título del tema" value={topicTitle} onChange={(e) => setTopicTitle(e.target.value)} placeholder="Ej: Tema 2 - Búsqueda" autoFocus />
          <div className="flex justify-end gap-3">
            <Button variant="ghost" onClick={() => setTopicModal(false)}>Cancelar</Button>
            <Button onClick={handleTopicSave} disabled={!topicTitle.trim()}>{editingTopic ? 'Guardar' : 'Crear tema'}</Button>
          </div>
        </div>
      </Modal>

      {/* Modal pregunta */}
      <Modal open={questionModal} onClose={() => { setQuestionModal(false); setEditingQuestion(null); }} title={editingQuestion ? 'Editar pregunta' : 'Nueva pregunta'} size="lg">
        {subjectId && (
          <QuestionForm
            topics={subjectTopics}
            initial={editingQuestion ?? undefined}
            subjectId={subjectId}
            onSave={handleQuestionSave}
            onCancel={() => { setQuestionModal(false); setEditingQuestion(null); }}
          />
        )}
      </Modal>

      {/* Modal página (tarjeta de página) */}
      <Modal open={pageModal} onClose={() => setPageModal(false)} title="Nueva página de estudio" size="lg">
        {subjectId && (
          <PageCardForm
            topics={subjectTopics}
            subjectId={subjectId}
            onSave={async (data) => { await createQuestion(data); setPageModal(false); }}
            onCancel={() => setPageModal(false)}
          />
        )}
      </Modal>

      {/* Modal preview pregunta */}
      {previewQuestion && (
        <Modal
          open={!!previewQuestion}
          onClose={() => setPreviewQuestion(null)}
          title={previewQuestion.prompt.slice(0, 60) + (previewQuestion.prompt.length > 60 ? '…' : '')}
          size="lg"
        >
          <div className="flex flex-col gap-4">
            {/* Badges */}
            <div className="flex items-center gap-2 flex-wrap">
              <TypeBadge type={previewQuestion.type} />
              {previewQuestion.origin && (
                <Badge color={ORIGIN_COLORS[previewQuestion.origin]}>
                  {ORIGIN_LABELS[previewQuestion.origin]}
                </Badge>
              )}
              {previewQuestion.difficulty && (
                <span className="text-xs text-ink-500">{`${previewQuestion.difficulty}/5`}</span>
              )}
            </div>
            <QuestionPreviewContent
              question={previewQuestion}
              onExplanationGenerated={(explanation) => {
                setPreviewQuestion((q) =>
                  q ? { ...q, explanation } : null
                );
              }}
            />
            <div className="flex flex-wrap justify-end gap-2 pt-2 border-t border-ink-800">
              {hoard && <CopyFamilyAddress uri={familyAddress('question', serverIdFor('question', previewQuestion.id))} />}
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setEditingQuestion(previewQuestion);
                  setPreviewQuestion(null);
                  setQuestionModal(true);
                }}
              >
                Editar
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setPreviewQuestion(null)}>
                Cerrar
              </Button>
              
            </div>
          </div>
        </Modal>
      )}

      {/* Modal crear pregunta desde texto seleccionado en PDF */}
      {createFromPdf && pdfSelectedText && (
        <Modal open onClose={() => { setCreateFromPdf(false); setPdfSelectedText(''); }} title="Crear pregunta desde texto seleccionado">
          <div className="mb-3 p-3 bg-ink-600 border border-amber-500/20 rounded-lg">
            <p className="text-xs text-amber-600 mb-1">Texto seleccionado:</p>
            <p className="text-sm text-ink-300 line-clamp-3">{pdfSelectedText}</p>
          </div>
          <QuestionForm
            subjectId={subjectId!}
            topics={topics.filter((t) => t.subjectId === subjectId)}
            initial={{
              subjectId: subjectId!,
              topicId: viewPdfTopic?.id ?? topics.find((t) => t.subjectId === subjectId)?.id ?? '',
              type: 'DESARROLLO',
              prompt: pdfSelectedText,
              stats: { seen: 0, correct: 0, wrong: 0 },
            } as any}
            onSave={async (data) => {
              await createQuestion(data);
              setCreateFromPdf(false);
              setPdfSelectedText('');
            }}
            onCancel={() => { setCreateFromPdf(false); setPdfSelectedText(''); }}
          />
        </Modal>
      )}

      {/* Modal aviso de almacenamiento insuficiente */}
      <Modal
        open={!!storageAlert}
        onClose={() => setStorageAlert(null)}
        title={storageAlert?.suggestFsa ? 'Almacenamiento casi lleno' : 'Sin espacio disponible'}
        size="sm"
      >
        {storageAlert && (
          <div className="flex flex-col gap-4">
            <p className="text-sm text-ink-300">{storageAlert.msg}</p>
            {storageAlert.suggestFsa && (
              <div className="flex flex-col gap-2 p-3 bg-ink-600 border border-amber-500/20 rounded-lg">
                <p className="text-sm text-amber-300 font-medium">Solución recomendada</p>
                <p className="text-xs text-ink-400">
                  Configura una <strong>carpeta de disco</strong> en Ajustes → Almacenamiento para guardar
                  archivos directamente en tu ordenador, sin límite de quota del navegador.
                </p>
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2 border-t border-ink-800">
              <Button variant="ghost" size="sm" onClick={() => setStorageAlert(null)}>
                Cerrar
              </Button>
              {storageAlert.suggestFsa && (
                <Button size="sm" onClick={() => { setStorageAlert(null); navigate('/settings'); }}>
                  Ir a Ajustes
                </Button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

// ─── Resources Tab ──────────────────────────────────────────────────────────

interface ResourcesTabProps {
  subject: import('@/domain/models').Subject;
  subjectId: string;
  resources: ResourceCategory[];
  loading: boolean;
  /** Prefixed filenames stored in IndexedDB, e.g. "Examenes/file.pdf" */
  dbFiles: Set<string>;
  onUpload: (categorySlug: string, files: FileList) => Promise<void>;
  onDelete: (categorySlug: string, filename: string) => Promise<void>;
  synthesisJobs: Record<string, SynthesisProgress>;
}

const CATEGORY_ICONS: Record<string, string> = {
  'Temas': 'folder',
  'Exámenes': 'folder',
  'Resúmenes': 'folder',
  'Práctica': 'folder',
};

// Extensiones que el navegador puede renderizar en una pestaña; el resto se descarga.
const INLINE_VIEWABLE = new Set([
  'pdf', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp',
  'txt', 'md', 'html', 'htm', 'json', 'csv',
]);

/**
 * Abre el archivo en una pestaña nueva si el navegador puede mostrarlo (PDF, imágenes…);
 * en caso contrario (docx, pptx, xlsx, zip…) lo descarga con su nombre original en lugar
 * de abrir una pestaña con el binario en crudo.
 */
function openOrDownload(url: string, filename: string) {
  const dot = filename.lastIndexOf('.');
  const ext = dot >= 0 ? filename.slice(dot + 1).toLowerCase() : '';
  if (INLINE_VIEWABLE.has(ext)) {
    window.open(url, '_blank');
    return;
  }
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function ResourcesTab({ subject, subjectId, resources, loading, dbFiles, onUpload, onDelete, synthesisJobs }: ResourcesTabProps) {
  const slug = slugify(subject.name);
  const navigate = useNavigate();

  const [dragOverCat, setDragOverCat] = useState<string | null>(null);
  const [uploadingCat, setUploadingCat] = useState<string | null>(null);
  const [collapsedCats, setCollapsedCats] = useState<Set<string>>(new Set());

  const toggleCat = (slug: string) => {
    setCollapsedCats((prev) => {
      const next = new Set(prev);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      return next;
    });
  };

  // Open a file: try static URL first, then IndexedDB blob
  const handleFileClick = async (file: ResourceFile, categorySlug: string, subcategoryName?: string) => {
    // Los PDFs de temas se almacenan directamente bajo el subjectId (no como recurso categorizado)
    if (categorySlug === 'Temas') {
      // 1. Intentar URL estática
      const staticUrl = resourcesUrl(`resources/${slug}/Temas/${file.name}`);
      try {
        const res = await fetch(staticUrl, { method: 'HEAD' });
        if (res.ok) {
          const ct = res.headers.get('Content-Type') ?? '';
          if (!ct.includes('text/html')) {
            openOrDownload(staticUrl, file.name);
            return;
          }
        }
      } catch {}
      // 2. Intentar desde pdfStorage (IndexedDB/FSA)
      const blobUrl = await getPdfBlobUrl(subjectId, file.name);
      if (blobUrl) {
        openOrDownload(blobUrl, file.name);
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
      } else {
        alert('Archivo no encontrado');
      }
      return;
    }

    const staticPath = subcategoryName
      ? `${categorySlug}/${subcategoryName}/${file.name}`
      : `${categorySlug}/${file.name}`;
    const staticUrl = resourcesUrl(`resources/${slug}/${staticPath}`);

    try {
      const res = await fetch(staticUrl, { method: 'HEAD' });
      if (res.ok) {
        const ct = res.headers.get('Content-Type') ?? '';
        if (!ct.includes('text/html')) {
          openOrDownload(staticUrl, file.name);
          return;
        }
      }
    } catch {}

    const dbPath = subcategoryName
      ? `${categorySlug}/${subcategoryName}/${file.name}`
      : `${categorySlug}/${file.name}`;
    const blobUrl = await getResourceBlobUrl(subject.id, dbPath);

    if (blobUrl) {
      openOrDownload(blobUrl, file.name);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
    } else {
      alert('Archivo no encontrado');
    }
  };

  const handleDrop = async (categorySlug: string, e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOverCat(null);
    const files = e.dataTransfer.files;
    if (!files.length) return;
    setUploadingCat(categorySlug);
    try {
      await onUpload(categorySlug, files);
    } finally {
      setUploadingCat(null);
    }
  };

  const handleFileInput = async (categorySlug: string, files: FileList | null) => {
    if (!files?.length) return;
    setUploadingCat(categorySlug);
    try {
      await onUpload(categorySlug, files);
    } finally {
      setUploadingCat(null);
    }
  };

  const handleDelete = async (categorySlug: string, filename: string, subcategoryName?: string) => {
    if (!confirm(`¿Eliminar "${filename}"?`)) return;
    const prefixed = subcategoryName ? `${filename}` : filename;
    await onDelete(categorySlug, subcategoryName ? `${subcategoryName}/${prefixed}` : prefixed);
  };

  const isDbFile = (categorySlug: string, filename: string, subcategoryName?: string) => {
    const key = subcategoryName
      ? `${categorySlug}/${subcategoryName}/${filename}`
      : `${categorySlug}/${filename}`;
    return dbFiles.has(key);
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <p className="text-ink-500">Cargando…</p>
      </div>
    );
  }

  return (
    <div className="recursos">
      {resources.map((cat) => {
        const own = cat.slug !== 'Temas';
        const row = (f: ResourceFile, sub?: string) => {
          const path = sub ? `${cat.slug}/${sub}/${f.name}` : `${cat.slug}/${f.name}`;
          const pdf = f.name.toLowerCase().endsWith('.pdf');
          return (
            <li key={f.path || path} className="linea">
              <Icon n={getFileIcon(f.name)} className="text-ink-500" />
              <button type="button" className="enlace h-crece" title={f.name} onClick={() => void handleFileClick(f, cat.slug, sub)}>{f.name}</button>
              {pdf && (
                <Button size="sm" variant="ghost" title="Escuchar" aria-label={`Escuchar ${f.name}`}
                  onClick={() => navigate(!own && f.topicId ? `/subject/${subject.id}/listen/${f.topicId}` : `/subject/${subject.id}/listen-resource?file=${encodeURIComponent(path)}`)}>
                  <Icon n="headphones" />{own && <ResourceWavStatusIcon resourceFile={path} synthesisJobs={synthesisJobs} />}
                </Button>
              )}
              {own && isDbFile(cat.slug, f.name, sub) && (
                <Button size="sm" variant="ghost" title="Eliminar" aria-label={`Eliminar ${f.name}`} onClick={() => void handleDelete(cat.slug, f.name, sub)}><Icon n="x" /></Button>
              )}
            </li>
          );
        };
        const open = !collapsedCats.has(cat.slug);
        const total = cat.files.length + (cat.subcategories?.reduce((n, sc) => n + sc.files.length, 0) ?? 0);
        return (
          <section key={cat.slug} data-suelta={dragOverCat === cat.slug || undefined}
            onDragOver={own ? (e) => { e.preventDefault(); setDragOverCat(cat.slug); } : undefined}
            onDragLeave={own ? (e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragOverCat(null); } : undefined}
            onDrop={own ? (e) => void handleDrop(cat.slug, e) : undefined}>
            <header>
              <button type="button" className="h-crece" aria-expanded={open} onClick={() => toggleCat(cat.slug)} disabled={!total}>
                {total > 0 && <Icon n={open ? 'down' : 'next'} />}<b>{cat.name}</b>{total > 0 && <span className="text-ink-500">{total}</span>}
              </button>
              {own && (
                <label className="h-btn h-btn-s h-btn-0">
                  {uploadingCat === cat.slug ? 'Subiendo…' : <><Icon n="plus" />Subir</>}
                  <input type="file" multiple className="sr-only" aria-label={`Subir a ${cat.name}`} onChange={(e) => void handleFileInput(cat.slug, e.target.files)} />
                </label>
              )}
            </header>
            {open && total > 0 && (
              <ul>
                {cat.files.map((f) => row(f))}
                {cat.subcategories?.filter((sc) => sc.files.length > 0).map((sc) => (
                  <li key={sc.name}><p className="text-xs text-ink-500 pt-2 px-2">{sc.name}</p><ul>{sc.files.map((f) => row(f, sc.name))}</ul></li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
      <p className="p-3 text-ink-500">Suelta archivos sobre un apartado para guardarlos en él.</p>
    </div>
  );
}

function getFileIcon(filename: string): string {
  const ext = filename.split('.').pop()?.toLowerCase() ?? '';
  const icons: Record<string, string> = {
    ipynb: 'note', md: 'note', txt: 'note', zip: 'folder', png: 'image', jpg: 'image', jpeg: 'image',
  };
  return icons[ext] ?? 'file';
}

// ─── Practice config ──────────────────────────────────────────────────────────

const ALL_TYPES: { type: QuestionType; label: string }[] = [
  { type: 'TEST', label: 'Test' },
  { type: 'DESARROLLO', label: 'Desarrollo' },
  { type: 'COMPLETAR', label: 'Completar' },
  { type: 'PRACTICO', label: 'Práctico' },
];

interface PracticeConfigProps {
  subjectId: string;
  topics: import('@/domain/models').Topic[];
  questions: Question[];
  defaultTopicId?: string;
  autostart?: string;
}

function PracticeConfig({ subjectId, topics, questions, defaultTopicId, autostart }: PracticeConfigProps) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<'random' | 'all' | 'failed' | 'topic' | 'smart' | 'starred' | 'exam'>(
    autostart === 'smart' ? 'smart' : defaultTopicId ? 'topic' : 'random'
  );
  const [count, setCount] = useState('20');
  const [topicId, setTopicId] = useState(defaultTopicId ?? '');
  // D1: Exam simulation
  const [examDuration, setExamDuration] = useState('60');

  // Type filter checklist — all enabled by default
  const [enabledTypes, setEnabledTypes] = useState<Set<QuestionType>>(new Set(['TEST', 'DESARROLLO', 'COMPLETAR', 'PRACTICO']));

  // Feature 4: Filters
  const [onlyUnseen, setOnlyUnseen] = useState(false);
  const [selectedDifficulties, setSelectedDifficulties] = useState<Set<number>>(new Set([1, 2, 3, 4, 5]));

  const toggleType = (t: QuestionType) => {
    setEnabledTypes((prev) => {
      const next = new Set(prev);
      if (next.has(t)) {
        // Don't allow deselecting all
        if (next.size > 1) next.delete(t);
      } else {
        next.add(t);
      }
      return next;
    });
  };

  // Count questions by type (to show next to checkbox)
  const countByType = (type: QuestionType) => questions.filter((q) => q.type === type).length;

  // Count by difficulty
  const countByDifficulty = (difficulty: number) => questions.filter((q) => q.difficulty === difficulty).length;

  // Filtered questions by enabled types
  const typeFilteredQuestions = questions.filter((q) => enabledTypes.has(q.type));

  const failedCount = typeFilteredQuestions.filter((q) => q.stats.lastResult === 'WRONG').length;

  const getSmartReviewCount = () => {
    const today = new Date().toISOString().split('T')[0];
    return typeFilteredQuestions.filter((q) =>
      !q.stats.nextReviewAt || q.stats.nextReviewAt <= today
    ).length;
  };
  const smartReviewCount = getSmartReviewCount();

  const starredCount = typeFilteredQuestions.filter((q) => q.starred).length;

  const getAvailableCount = () => {
    let base: Question[] = [];
    if (mode === 'failed') base = typeFilteredQuestions.filter((q) => q.stats.lastResult === 'WRONG');
    else if (mode === 'topic') base = typeFilteredQuestions.filter((q) => questionBelongsToTopic(q, topicId));
    else if (mode === 'smart') {
      const today = new Date().toISOString().split('T')[0];
      base = typeFilteredQuestions.filter((q) =>
        !q.stats.nextReviewAt || q.stats.nextReviewAt <= today
      );
      if (base.length === 0) base = typeFilteredQuestions;
    }
    else if (mode === 'starred') base = typeFilteredQuestions.filter((q) => q.starred);
    else base = typeFilteredQuestions;

    // Apply Feature 4 filters
    if (onlyUnseen) {
      base = base.filter((q) => q.stats.seen === 0);
    }
    if (selectedDifficulties.size < 5) {
      base = base.filter((q) => !q.difficulty || selectedDifficulties.has(q.difficulty));
    }

    return base.length;
  };
  const available = getAvailableCount();

  const handleStart = async () => {
    if (available === 0) return;
    let pool: Question[] = [];

    if (mode === 'all') pool = [...typeFilteredQuestions];
    else if (mode === 'failed') pool = typeFilteredQuestions.filter((q) => q.stats.lastResult === 'WRONG');
    else if (mode === 'topic') pool = typeFilteredQuestions.filter((q) => questionBelongsToTopic(q, topicId));
    else if (mode === 'smart') {
      const { sortByPriority } = await import('@/domain/spacedRepetition');
      const today = new Date().toISOString().split('T')[0];
      pool = typeFilteredQuestions.filter((q) =>
        !q.stats.nextReviewAt || q.stats.nextReviewAt <= today
      );
      pool = sortByPriority(pool);
      if (pool.length === 0) {
        pool = sortByPriority(typeFilteredQuestions).slice(0, 20);
      }
    }
    else if (mode === 'starred') {
      pool = typeFilteredQuestions.filter((q) => q.starred);
    }
    else if (mode === 'exam') {
      const n = Math.min(parseInt(count) || 20, typeFilteredQuestions.length);
      pool = [...typeFilteredQuestions].sort(() => Math.random() - 0.5).slice(0, n);
    }
    else {
      const n = Math.min(parseInt(count) || 20, typeFilteredQuestions.length);
      pool = [...typeFilteredQuestions].sort(() => Math.random() - 0.5).slice(0, n);
    }

    // Apply additional filters (Feature 4)
    if (onlyUnseen) {
      pool = pool.filter((q) => q.stats.seen === 0);
    }
    if (selectedDifficulties.size < 5) {
      pool = pool.filter((q) => !q.difficulty || selectedDifficulties.has(q.difficulty));
    }

    pool = pool.sort(() => Math.random() - 0.5);
    const { sessionRepo } = await import('@/data/repos');
    const sessionMode = mode === 'starred' ? 'failed' : mode === 'exam' ? 'exam' : mode; // reusar 'failed' como modo base para sesiones starring
    const session = await sessionRepo.create({ subjectId, mode: sessionMode as any, topicId: mode === 'topic' ? topicId : undefined, questionIds: pool.map((q) => q.id) });
    const examParams = mode === 'exam' ? `?examMode=true&duration=${examDuration}` : '';
    navigate(`/practice/${session.id}${examParams}`);
  };

  // Auto-launch cuando viene del badge "Repaso de hoy" (A1)
  const autostartedRef = useRef(false);
  useEffect(() => {
    if (autostart === 'smart' && !autostartedRef.current && questions.length > 0) {
      autostartedRef.current = true;
      handleStart();
    }
  }, [autostart, questions.length]);

  const handleFlashcard = () => {
    if (available === 0) return;
    const params = new URLSearchParams();
    if (mode === 'topic' && topicId) params.set('topic', topicId);
    params.set('mode', mode === 'all' ? 'all' : mode === 'failed' ? 'failed' : 'random');
    params.set('types', [...enabledTypes].join(','));
    if (mode === 'random') params.set('count', count);
    navigate(`/flashcard/${subjectId}?${params.toString()}`);
  };

  return (
    <form className="practicar" onSubmit={(e) => { e.preventDefault(); void handleStart(); }}>
      <div role="radiogroup" aria-label="Qué practicar" className="modos">
        {([['smart', 'Repaso de hoy', smartReviewCount], ['random', 'Al azar', typeFilteredQuestions.length], ['failed', 'Las que he fallado', failedCount], ['starred', 'Marcadas como difíciles', starredCount],
          ['topic', 'Un tema', topics.length], ['all', 'Todas', typeFilteredQuestions.length], ['exam', 'Simulacro con reloj', typeFilteredQuestions.length]] as const).map(([id, label, n]) => (
          <button key={id} type="button" role="radio" aria-checked={mode === id} aria-pressed={mode === id} className="h-fila" onClick={() => setMode(id as typeof mode)}><span className="h-crece">{label}</span><small>{n}</small></button>
        ))}
      </div>
      <div>
        {mode === 'topic' && <label className="h-dato"><span>Tema</span><select className="h-sel" value={topicId} onChange={(e) => setTopicId(e.target.value)}><option value="">Elige un tema</option>
          {topics.map((t) => <option key={t.id} value={t.id}>{t.title} ({typeFilteredQuestions.filter((q) => questionBelongsToTopic(q, t.id)).length})</option>)}</select></label>}
        {(mode === 'random' || mode === 'exam') && <label className="h-dato"><span>Preguntas</span><input type="number" className="h-campo" min="1" max={typeFilteredQuestions.length} value={count} onChange={(e) => setCount(e.target.value)} /></label>}
        {mode === 'exam' && <label className="h-dato"><span>Minutos</span><input type="number" className="h-campo" min="5" max="300" value={examDuration} onChange={(e) => setExamDuration(e.target.value)} /></label>}
        <div className="h-dato items-start"><span className="pt-1">Tipos</span><div className="py-1">{ALL_TYPES.map(({ type, label }) => (
          <label key={type} className="casilla"><input type="checkbox" className="h-cas" checked={enabledTypes.has(type)} onChange={() => toggleType(type)} /><span className="h-crece">{label}</span><small>{countByType(type)}</small></label>))}</div></div>
        <div className="h-dato"><span>Dificultad</span><div className="flex gap-1" role="group" aria-label="Dificultad">{[1, 2, 3, 4, 5].map((level) => (
          <button key={level} type="button" className="h-btn h-btn-s" aria-pressed={selectedDifficulties.has(level)} title={`${countByDifficulty(level)} preguntas`} onClick={() => setSelectedDifficulties((prev) => {
            const next = new Set(prev);
            if (next.has(level)) { if (next.size > 1) next.delete(level); } else next.add(level);
            return next;
          })}>{level}</button>))}</div></div>
        <label className="casilla mt-1 pl-[112px]"><input type="checkbox" className="h-cas" checked={onlyUnseen} onChange={(e) => setOnlyUnseen(e.target.checked)} /><span className="h-crece">Solo las que no he visto</span><small>{typeFilteredQuestions.filter((q) => q.stats.seen === 0).length}</small></label>
        <div className="pie"><Button type="submit" disabled={available === 0 || (mode === 'topic' && !topicId)}>Empezar, {available} {available === 1 ? 'pregunta' : 'preguntas'}</Button>
          <button type="button" className="h-btn" onClick={handleFlashcard} disabled={available === 0 || (mode === 'topic' && !topicId)}>Como tarjetas</button></div>
      </div>
    </form>
  );
}
