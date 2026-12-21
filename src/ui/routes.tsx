import { Suspense, lazy } from 'react';
import { HashRouter, Routes, Route, Navigate, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { FaustusCopilot } from './components/FaustusCopilot';

// ── Rutas críticas: carga inmediata ────────────────────────────────────────
// Estas páginas se usan desde el primer segundo, no se difieren.
import { HomePage } from './pages/Home';
import { SearchPage } from './pages/Search';
import { Shell } from './shell/Shell';
import { SubjectView } from './pages/SubjectView';
import { PracticeSessionPage } from './pages/PracticeSession';
import { ResultsPage } from './pages/Results';
import { SettingsPage } from './pages/Settings';

// ── Rutas pesadas: carga diferida (lazy) ───────────────────────────────────
// Se divide el bundle: PDF.js, TTS, stats y flashcards solo se descargan
// cuando el usuario navega a esas páginas por primera vez.
const FlashcardPage        = lazy(() => import('./pages/Flashcard').then(m => ({ default: m.FlashcardPage })));
const DeliverablesPage     = lazy(() => import('./pages/Deliverables').then(m => ({ default: m.DeliverablesPage })));
const StatsPage            = lazy(() => import('./pages/Stats').then(m => ({ default: m.StatsPage })));
const GlobalStatsPage      = lazy(() => import('./pages/GlobalStats').then(m => ({ default: m.GlobalStatsPage })));
const ReadModePage         = lazy(() => import('./pages/ReadMode').then(m => ({ default: m.ReadModePage })));
const PdfListenMode        = lazy(() => import('./pages/PdfListenMode').then(m => ({ default: m.PdfListenMode })));
const SessionHistoryPage   = lazy(() => import('./pages/SessionHistory').then(m => ({ default: m.SessionHistoryPage })));
const GlobalPracticePage   = lazy(() => import('./pages/GlobalPracticePage').then(m => ({ default: m.GlobalPracticePage })));
const PdfToolsPage         = lazy(() => import('./pages/PdfToolsPage').then(m => ({ default: m.PdfToolsPage })));
const MarketplacePage      = lazy(() => import('./pages/Marketplace').then(m => ({ default: m.MarketplacePage })));
// Rol Profesor: clases, exámenes, rúbricas, entregas y análisis (datos locales).
const TeacherHome          = lazy(() => import('./pages/teacher/TeacherHome').then(m => ({ default: m.TeacherHome })));
const TeacherExamPage      = lazy(() => import('./pages/teacher/TeacherExamPage').then(m => ({ default: m.TeacherExamPage })));
const GradingBatchPage     = lazy(() => import('./pages/teacher/GradingBatchPage').then(m => ({ default: m.GradingBatchPage })));
// Cuaderno (Hypatia's Hoard): solo existe en el build local (VITE_HOARD=1); la página además
// comprueba isHoardMode(). En el build público la ruta ni se registra.
const NotebookPage         = import.meta.env.VITE_HOARD === '1'
  ? lazy(() => import('./pages/Notebook').then(m => ({ default: m.NotebookPage })))
  : null;
// Abrir por URI: un elemento que nombra la memoria central (fuente, cita, pregunta) en su asignatura.
const OpenItemPage         = import.meta.env.VITE_HOARD === '1'
  ? lazy(() => import('./pages/OpenItem').then(m => ({ default: m.OpenItemPage })))
  : null;
const CalculatorsPage      = import.meta.env.VITE_HOARD === '1'
  ? lazy(() => import('./pages/Calculators').then(m => ({ default: m.CalculatorsPage })))
  : null;
// Repaso oral (pregunta leída, respuesta de viva voz): necesita el servidor local.
const OralReviewPage       = import.meta.env.VITE_HOARD === '1'
  ? lazy(() => import('./pages/OralReview').then(m => ({ default: m.OralReviewPage })))
  : null;

// ── Spinner de carga para rutas diferidas ──────────────────────────────────
function PageLoader() {
  return <p className="p-4 text-ink-500" role="status">Cargando</p>;
}

/** The front page, or the search when its address asks for one (`/?in=evidence&report=...`). */
function StartPage() {
  const [params] = useSearchParams();
  return params.has('in') || params.has('q') ? <SearchPage /> : <HomePage />;
}

/** Each address of a subject starts from its own tab, filters and selection. */
function SubjectPage() {
  const { pathname, search } = useLocation();
  return <SubjectView key={pathname + search} />;
}

function NotebookRoute() {
  const { pathname, search } = useLocation();
  return NotebookPage ? <NotebookPage key={pathname + search} /> : null;
}

function FamilyOpenPage() {
  const { kind, id } = useParams();
  const target = kind === 'citation' ? /^evidence:([^:]+)(?::quote:(\d+))?$/.exec(id ?? '') : null;
  if (target) {
    const [, report, quote] = target;
    const params = new URLSearchParams({ in: 'evidence', report });
    if (quote) params.set('passage', quote);
    return <Navigate to={`/?${params}`} replace />;
  }
  return OpenItemPage ? <OpenItemPage /> : null;
}

export function AppRouter() {
  return (
    <HashRouter>
      <Shell><Suspense fallback={<PageLoader />}>
        <Routes>
          <Route path="/"                                      element={<StartPage />} />
          {CalculatorsPage && <Route path="/math"              element={<CalculatorsPage />} />}
          <Route path="/marketplace"                              element={<MarketplacePage />} />
          <Route path="/pdf-tools"                             element={<PdfToolsPage />} />
          <Route path="/global-practice"                       element={<GlobalPracticePage />} />
          <Route path="/subject/:subjectId"                    element={<SubjectPage />} />
          <Route path="/subject/:subjectId/stats"              element={<StatsPage />} />
          {NotebookPage && (
            <Route path="/subject/:subjectId/notebook"         element={<NotebookRoute />} />
          )}
          {OpenItemPage && (
            <Route path="/open/:kind/:id"                      element={<FamilyOpenPage />} />
          )}
          <Route path="/subject/:subjectId/read/:topicId"      element={<ReadModePage />} />
          <Route path="/subject/:subjectId/listen/:topicId"    element={<PdfListenMode />} />
          <Route path="/subject/:subjectId/listen-resource"   element={<PdfListenMode />} />
          <Route path="/practice/:sessionId"                   element={<PracticeSessionPage />} />
          <Route path="/results/:sessionId"                    element={<ResultsPage />} />
          <Route path="/settings"                              element={<SettingsPage />} />
          <Route path="/flashcard/:subjectId"                  element={<FlashcardPage />} />
          {OralReviewPage && (
            <Route path="/oral"                                element={<OralReviewPage />} />
          )}
          {OralReviewPage && (
            <Route path="/oral/:subjectId"                     element={<OralReviewPage />} />
          )}
          <Route path="/deliverables"                          element={<DeliverablesPage />} />
          <Route path="/sessions"                              element={<SessionHistoryPage />} />
          <Route path="/stats"                                 element={<GlobalStatsPage />} />
          <Route path="/teacher"                               element={<TeacherHome />} />
          <Route path="/teacher/exam/:examId"                  element={<TeacherExamPage />} />
          <Route path="/teacher/batch/:batchId"                element={<GradingBatchPage />} />
          <Route path="*"                                      element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense></Shell>
      <FaustusCopilot />
    </HashRouter>
  );
}
