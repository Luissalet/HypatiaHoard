import { useEffect, useState, type FormEvent } from 'react';
import { hoardJson } from '@/data/hoardClient';
import { Button } from '@/ui/components';

interface PracticeSet {
  id: string;
  name: string;
  questionIds: string[];
}

const copy = {
  es: {
    title: 'Listas de práctica', name: 'Nombre de la lista', save: 'Guardar selección',
    saving: 'Guardando…', saved: 'Lista guardada.', loading: 'Cargando listas…',
    empty: 'Aún no hay listas de práctica.', loadError: 'No se han podido cargar las listas.',
    saveError: 'No se ha podido guardar la lista.', removeError: 'No se ha podido quitar la lista.',
    retry: 'Reintentar', practise: 'Practicar', remove: 'Quitar lista', questions: 'preguntas', question: 'pregunta',
  },
  en: {
    title: 'Practice sets', name: 'Set name', save: 'Save selection',
    saving: 'Saving…', saved: 'Set saved.', loading: 'Loading sets…',
    empty: 'No practice sets yet.', loadError: 'The sets could not be loaded.',
    saveError: 'The set could not be saved.', removeError: 'The set could not be removed.',
    retry: 'Try again', practise: 'Practise', remove: 'Remove set', questions: 'questions', question: 'question',
  },
};

export function PracticeSets({ selectedQuestions, english, starting, onPractise }: {
  selectedQuestions: string[];
  english: boolean;
  starting: boolean;
  onPractise: (serverIds: string[]) => void;
}) {
  const labels = english ? copy.en : copy.es;
  const [open, setOpen] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [sets, setSets] = useState<PracticeSet[] | null>();
  const [name, setName] = useState('');
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState<string>();
  const [message, setMessage] = useState<'saved' | 'saveError' | 'removeError'>();

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    void hoardJson<{ sets: PracticeSet[] }>('/study/practice-sets', { signal: controller.signal })
      .then(({ sets }) => {
        if (!controller.signal.aborted) setSets(sets);
      })
      .catch(() => {
        if (!controller.signal.aborted) setSets(null);
      });
    return () => controller.abort();
  }, [open, attempt]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage(undefined);
    try {
      const { serverIdFor, syncNow } = await import('@/data/hoardSync');
      await syncNow();
      const { set } = await hoardJson<{ set: PracticeSet }>('/study/practice-sets', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, question_ids: selectedQuestions.map((id) => serverIdFor('question', id)) }),
      });
      setSets((current) => [...(current ?? []).filter(({ id }) => id !== set.id), set]
        .sort((a, b) => a.name.localeCompare(b.name)));
      setName('');
      setMessage('saved');
    } catch {
      setMessage('saveError');
    } finally {
      setSaving(false);
    }
  }

  async function remove(id: string) {
    setRemoving(id);
    setMessage(undefined);
    try {
      await hoardJson(`/study/practice-sets/${encodeURIComponent(id)}`, { method: 'DELETE' });
      setSets((current) => current?.filter((item) => item.id !== id));
    } catch {
      setMessage('removeError');
    } finally {
      setRemoving(undefined);
    }
  }

  return (
    <details className="mt-2 rounded-lg border border-ink-700 bg-ink-800/50" onToggle={(event) => {
      setOpen(event.currentTarget.open);
    }}>
      <summary className="cursor-pointer rounded-lg px-3 py-2 text-sm text-ink-100">{labels.title}</summary>
      <div className="space-y-2 px-3 pb-3">
        {sets === undefined && <p role="status" className="text-sm text-ink-300">{labels.loading}</p>}
        {sets === null && (
          <div className="flex flex-wrap items-center gap-2">
            <p role="alert" className="text-sm text-ink-300">{labels.loadError}</p>
            <Button size="sm" variant="ghost" onClick={() => { setSets(undefined); setAttempt((n) => n + 1); }}>{labels.retry}</Button>
          </div>
        )}
        {selectedQuestions.length > 0 && (
          <form onSubmit={save} className="flex flex-wrap items-end gap-2">
            <label className="min-w-0 flex-1 basis-40 text-sm text-ink-300">
              {labels.name}
              <input value={name} onChange={(event) => setName(event.target.value)}
                className="mt-1 w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-ink-100" />
            </label>
            <Button type="submit" size="sm" variant="secondary" disabled={!name.trim() || !sets || !!removing} loading={saving}>
              {saving ? labels.saving : labels.save}
            </Button>
          </form>
        )}
        {message && <p role={message === 'saved' ? 'status' : 'alert'} className="text-sm text-ink-300">{labels[message]}</p>}
        {sets?.length === 0 && <p className="text-sm text-ink-300">{labels.empty}</p>}
        {!!sets?.length && (
          <ul className="divide-y divide-ink-700">
            {sets.map((set) => (
              <li key={set.id} className="flex flex-wrap items-center gap-x-2 py-2">
                <div className="min-w-0 flex-1 basis-32">
                  <p className="break-words text-sm text-ink-100">{set.name}</p>
                  <p className="text-xs text-ink-300">
                    {set.questionIds.length} {set.questionIds.length === 1 ? labels.question : labels.questions}
                  </p>
                </div>
                <Button size="sm" disabled={starting || !!removing} onClick={() => onPractise(set.questionIds)}
                  aria-label={`${labels.practise}: ${set.name}`}>{labels.practise}</Button>
                <Button size="sm" variant="ghost" loading={removing === set.id} disabled={!!removing || saving || starting}
                  onClick={() => void remove(set.id)} aria-label={`${labels.remove}: ${set.name}`}>{labels.remove}</Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}
