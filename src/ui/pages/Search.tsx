import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useStore } from '@/ui/store';
import { Button, TYPE_LABEL } from '@/ui/components';
import { db } from '@/data/db';
import { useHoardMode } from '@/data/hoardMode';
import { hoardJson } from '@/data/hoardClient';
import { Icon } from '@/ui/components/Icon';
import { LibrarySearch } from '@/ui/components/LibrarySearch';
import { PassageBookmarks } from '@/ui/components/PassageBookmarks';
import { EvidenceNotebook } from '@/ui/components/EvidenceNotebook';
import { PracticeSets } from '@/ui/components/PracticeSets';
import { FamilyLibrarySearch } from '@/ui/components/FamilyLibrarySearch';

interface SearchQuestion {
  questionId: string;
  subjectId: string;
  subjectName: string;
  topicName: string;
  prompt: string;
  type: keyof typeof TYPE_LABEL;
}

/** One search for everything in the bank and the notebooks: questions, passages, what was saved, reports and the family. */
export function SearchPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const hoard = useHoardMode();
  const english = navigator.language.toLowerCase().startsWith('en');
  const { subjects, loadSubjects } = useStore();
  useEffect(() => { if (!subjects.length) void loadSubjects(); }, []);

  // Global search state
  const globalSearch = searchParams.get('q') ?? '';
  const searchMode = searchParams.get('in') ?? 'questions';
  const updateSearch = (name: 'q' | 'in', value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(name, value);
    else next.delete(name);
    setSearchParams(next, { replace: true });
  };
  const searchPassages = hoard && searchMode === 'passages';
  const showBookmarks = hoard && searchMode === 'saved';
  const showEvidence = hoard && searchMode === 'evidence';
  const searchFamily = hoard && searchMode === 'family';
  const [globalSearchResults, setGlobalSearchResults] = useState<SearchQuestion[]>([]);
  const [globalSearching, setGlobalSearching] = useState(false);
  const [globalSearchError, setGlobalSearchError] = useState(false);
  const [selection, setSelection] = useState<SearchQuestion[]>([]);
  const selectedQuestions = selection.map(({ questionId }) => questionId);
  const [startingSelection, setStartingSelection] = useState(false);
  const [selectionError, setSelectionError] = useState(false);
  const [pendingSession, setPendingSession] = useState<string>();

  function removeFromSelection(id: string) {
    setSelection((previous) => previous.filter(({ questionId }) => questionId !== id));
    setSelectionError(false);
  }

  async function practiseSelection(savedIds?: string[]) {
    setStartingSelection(true);
    setSelectionError(false);
    try {
      const { syncNow, serverIdFor, localIdsFor } = await import('@/data/hoardSync');
      let id = pendingSession;
      if (!id) {
        await syncNow();
        const { session } = await hoardJson<{ session: { id: string } }>('/study/selection', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question_ids: savedIds ?? selectedQuestions.map((question) => serverIdFor('question', question)) }),
        });
        id = session.id;
        setPendingSession(id);
      }
      await syncNow();
      for (const localId of [...localIdsFor('session', id), id]) {
        if (await db.sessions.get(localId)) {
          setPendingSession(undefined);
          setSelection([]);
          navigate(`/practice/${encodeURIComponent(localId)}`);
          return;
        }
      }
      setSelectionError(true);
    } catch {
      setSelectionError(true);
    } finally {
      setStartingSelection(false);
    }
  }

  // ── Global search ─────────────────────────────────────────────────────────
  useEffect(() => {
    setGlobalSearchError(false);
    if (searchPassages || searchFamily || showBookmarks || showEvidence || !globalSearch.trim()) {
      setGlobalSearching(false);
      setGlobalSearchResults([]);
      return;
    }
    setGlobalSearching(true);
    let current = true;
    const timer = setTimeout(async () => {
      try {
        const terms = globalSearch.toLowerCase().trim().split(/\s+/);
        const [allQuestions, allTopics] = await Promise.all([db.questions.toArray(), db.topics.toArray()]);
        const topicMap = new Map(allTopics.map((t) => [t.id, t.title]));
        const results = allQuestions
          .filter((q) => {
            const hay = [q.prompt, q.explanation ?? '', q.modelAnswer ?? '', ...(q.tags ?? [])].join(' ').toLowerCase();
            return terms.every((t) => hay.includes(t));
          })
          .slice(0, 30)
          .map((q) => {
            const subject = subjects.find((s) => s.id === q.subjectId);
            return {
              questionId: q.id,
              subjectId: q.subjectId,
              subjectName: subject?.name ?? '?',
              topicName: topicMap.get(q.topicId) ?? '',
              prompt: q.prompt,
              type: q.type,
            };
          });
        if (current) setGlobalSearchResults(results);
      } catch {
        if (current) setGlobalSearchError(true);
      } finally {
        if (current) setGlobalSearching(false);
      }
    }, 300);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [globalSearch, subjects, searchPassages, searchFamily, showBookmarks, showEvidence]);

  const MODES = english ? { questions: 'Questions', passages: 'Passages', saved: 'Saved', family: 'Family', evidence: 'Evidence' }
    : { questions: 'Preguntas', passages: 'Pasajes', saved: 'Guardados', family: 'Familia', evidence: 'Evidencias' };
  const inQuestions = !searchPassages && !searchFamily && !showBookmarks && !showEvidence;
  const query = globalSearch.trim();

  return (
    <div className="flex h-full flex-col" lang={english ? 'en' : 'es'}>
      <div className="h-herr">
        {hoard && (
          <div role="group" aria-label={english ? 'Search in' : 'Buscar en'} className="h-seg">
            {(['questions', 'passages', 'saved', 'family', 'evidence'] as const).map((mode) => (
              <button type="button" key={mode} aria-pressed={searchMode === mode} onClick={() => updateSearch('in', mode === 'questions' ? 'questions' : mode)}>{MODES[mode]}</button>
            ))}
          </div>
        )}
        {!showEvidence && !showBookmarks && (
          <input type="search" autoFocus value={globalSearch} onChange={(event) => updateSearch('q', event.target.value)} className="h-campo max-w-md"
            placeholder={searchFamily ? (english ? 'Search or paste a family address' : 'Busca o pega una dirección de la familia')
              : searchPassages ? (english ? 'Search the notebooks' : 'Buscar en los cuadernos') : (english ? 'Search questions' : 'Buscar preguntas')}
            aria-label={searchFamily ? (english ? 'Find family sources' : 'Buscar fuentes de la familia')
              : searchPassages ? (english ? 'Find study passages' : 'Buscar pasajes de estudio') : (english ? 'Find questions' : 'Buscar preguntas')} />
        )}
      </div>
      <div className="h-rueda">
        {showEvidence ? <div className="p-3"><EvidenceNotebook english={english} subjects={subjects} /></div>
          : showBookmarks ? <div className="p-3"><PassageBookmarks english={english} subjects={subjects} /></div> : (
            <>
              {inQuestions && globalSearching && <p role="status" className="p-3 text-ink-300">{english ? 'Searching questions' : 'Buscando preguntas'}</p>}
              {inQuestions && globalSearchError && <p role="alert" className="p-3 text-rose-400">{english ? 'Questions could not be loaded.' : 'No se han podido cargar las preguntas.'}</p>}
              {inQuestions && query && !globalSearching && !globalSearchError && globalSearchResults.length === 0 && (
                <div className="h-vacio" role="status"><b>{english ? `No question with “${query}”` : `Ninguna pregunta con «${query}»`}</b>
                  <button type="button" className="h-btn" onClick={() => updateSearch('q', '')}>{english ? 'Clear the search' : 'Borrar la búsqueda'}</button></div>
              )}
              {inQuestions && query && globalSearchResults.length > 0 && (
                <table className="h-tabla tabla-fija" aria-busy={globalSearching}>
                  <colgroup>{hoard && <col style={{ width: 36 }} />}<col /><col className="solo-ancho" style={{ width: 190 }} /><col className="solo-ancho" style={{ width: 190 }} /><col style={{ width: 104 }} /></colgroup>
                  <thead><tr>{hoard && <th />}<th>{english ? 'Question' : 'Pregunta'}</th><th className="solo-ancho">{english ? 'Subject' : 'Asignatura'}</th><th className="solo-ancho">{english ? 'Topic' : 'Tema'}</th><th>{english ? 'Type' : 'Tipo'}</th></tr></thead>
                  <tbody>
                    {globalSearchResults.map((result) => (
                      <tr key={result.questionId}>
                        {hoard && <td><input type="checkbox" className="h-cas" aria-label={`${english ? 'Select' : 'Seleccionar'} ${result.prompt}`}
                          checked={selectedQuestions.includes(result.questionId)} disabled={startingSelection || !!pendingSession}
                          onChange={(event) => { if (event.target.checked) setSelection((previous) => [...previous, result]); else removeFromSelection(result.questionId); }} /></td>}
                        <td><Link className="block truncate hover:underline" to={`/subject/${encodeURIComponent(result.subjectId)}?tab=questions&question=${encodeURIComponent(result.questionId)}`}>{result.prompt}</Link></td>
                        <td className="solo-ancho text-ink-300">{result.subjectName}</td><td className="solo-ancho text-ink-300">{result.topicName}</td>
                        <td className="text-ink-500">{TYPE_LABEL[result.type]}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {inQuestions && hoard && selection.length > 0 && (
                <section className="border-t border-ink-700 p-3">
                  <h2 className="mb-1 font-semibold">{english ? 'Selection' : 'Selección'}</h2>
                  <ol>
                    {selection.map((question) => (
                      <li key={question.questionId} className="flex min-h-[30px] items-center gap-2">
                        <span className="min-w-0 flex-1 truncate">{question.prompt}</span><span className="solo-ancho text-xs text-ink-500">{question.subjectName}</span>
                        <button type="button" className="h-btn h-btn-0 h-btn-s h-btn-i" disabled={startingSelection || !!pendingSession}
                          aria-label={`${english ? 'Remove' : 'Quitar'}: ${question.prompt}`} onClick={() => removeFromSelection(question.questionId)}><Icon n="x" size={13} /></button>
                      </li>
                    ))}
                  </ol>
                </section>
              )}
              {inQuestions && hoard && (
                <div className="p-3">
                  <PracticeSets selectedQuestions={selectedQuestions} english={english} starting={startingSelection || !!pendingSession} onPractise={(ids) => void practiseSelection(ids)} />
                </div>
              )}
              {searchPassages && query && <div className="p-3"><LibrarySearch query={query} subjects={subjects} english={english} /></div>}
              {searchFamily && query && <div className="p-3"><FamilyLibrarySearch query={query} subjects={subjects} english={english} /></div>}
            </>
          )}
      </div>
      {hoard && inQuestions && (selectedQuestions.length > 0 || pendingSession || selectionError) && (
        <div className="flotante">
          <div className="h-flot h-suelto" role="toolbar" aria-label={english ? 'Selection' : 'Selección'}>
            <b>{selectionError ? (english ? 'The practice could not be opened' : 'No se ha podido abrir la práctica')
              : `${selectedQuestions.length} ${english ? 'questions' : selectedQuestions.length === 1 ? 'pregunta' : 'preguntas'}`}</b>
            <Button size="sm" onClick={() => void practiseSelection()} loading={startingSelection}>{pendingSession ? (english ? 'Open practice' : 'Abrir práctica') : (english ? 'Practise' : 'Practicar')}</Button>
            <button type="button" className="h-btn h-btn-0 h-btn-s" disabled={startingSelection}
              onClick={() => { setSelection([]); setPendingSession(undefined); setSelectionError(false); }}>{english ? 'Clear' : 'Vaciar'}</button>
          </div>
        </div>
      )}
    </div>
  );
}
