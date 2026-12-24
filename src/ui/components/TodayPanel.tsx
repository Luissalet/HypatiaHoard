/** What to study today: the questions due, the proposals waiting and what the coming days bring. */
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { hoardJson } from '@/data/hoardClient';
import { localIdsFor } from '@/data/hoardSync';
import { db } from '@/data/db';
import { familyLanguage } from './FamilyAddress';
import { Button } from './index';
import type { Subject } from '@/domain/models';
import { DATES } from '@/ui/spoken/say';

interface AgendaItem { id: string; title: string; start: string; kind: string; url?: string }
interface Waiting { uri: string; title: string; counts: { pending: number } }

const COPY = {
  es: { today: 'Hoy', due: (n: number) => (n === 1 ? '1 pregunta por repasar' : `${n} preguntas por repasar`), review: 'Repasar', coming: 'Próximos días', see: 'Ver',
    waiting: (n: number, title: string) => `${n} ${n === 1 ? 'cambio propuesto' : 'cambios propuestos'} en ${title}` },
  en: { today: 'Today', due: (n: number) => (n === 1 ? '1 question to review' : `${n} questions to review`), review: 'Review', coming: 'Coming days', see: 'View',
    waiting: (n: number, title: string) => `${n} proposed ${n === 1 ? 'change' : 'changes'} in ${title}` },
};

function dayText(value: string, lang: 'es' | 'en') {
  return new Date(`${value.slice(0, 10)}T12:00:00`).toLocaleDateString(DATES, { weekday: 'short', day: 'numeric', month: 'short' });
}

/** Ids of up to 60 questions due now: the overdue first, then the ones never seen. */
async function dueIds(subjects: Subject[]): Promise<string[]> {
  const today = new Date().toISOString().split('T')[0];
  const all = await db.questions.where('subjectId').anyOf(subjects.map((s) => s.id)).toArray();
  return all.filter((q) => !q.stats.nextReviewAt || q.stats.nextReviewAt <= today)
    .sort((a, b) => (a.stats.nextReviewAt ?? '9999').localeCompare(b.stats.nextReviewAt ?? '9999'))
    .slice(0, 60).map((q) => q.id);
}

export function TodayPanel({ subjects, due, busy, onReview }: { subjects: Subject[]; due: number; busy: boolean; onReview: (questionIds: string[]) => void }) {
  const navigate = useNavigate();
  const [agenda, setAgenda] = useState<AgendaItem[]>([]);
  const [waiting, setWaiting] = useState<Waiting[]>([]);
  useEffect(() => {
    const read = () => {
      hoardJson<{ items: AgendaItem[] }>('/study/today').then((day) => setAgenda(day.items)).catch(() => setAgenda([]));
      hoardJson<{ proposals: Waiting[] }>('/family/proposals').then((kept) => setWaiting(kept.proposals.filter((p) => p.counts.pending > 0))).catch(() => setWaiting([]));
    };
    read();
    window.addEventListener('hypatia-synced', read);
    return () => window.removeEventListener('hypatia-synced', read);
  }, [subjects]);

  const lang = familyLanguage();
  const copy = COPY[lang];
  if (!due && !agenda.length && !waiting.length) return null;

  const open = (item: AgendaItem) => navigate(item.url?.split('#')[1] || '/deliverables');
  const openWaiting = (uri: string) => {
    const serverId = uri.split('/').pop() ?? '';
    const local = localIdsFor('subject', serverId).find((id) => subjects.some((s) => s.id === id)) ?? serverId;
    navigate(`/subject/${local}?tab=questions`);
  };

  return (
    <section className="mb-6 flex flex-col gap-2" data-testid="today">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-xs font-medium text-ink-500 uppercase tracking-widest">{copy.today}{due > 0 ? ` · ${copy.due(due)}` : ''}</h2>
        {due > 0 && <Button size="sm" loading={busy} onClick={() => void dueIds(subjects).then(onReview)}>{copy.review}</Button>}
      </div>
      {waiting.map((p) => (
        <div key={p.uri} className="flex items-center gap-3 bg-amber-500/10 border border-amber-500/20 rounded-xl px-4 py-2">
          <span className="flex-1 min-w-0 text-sm text-ink-200">{copy.waiting(p.counts.pending, p.title)}</span>
          <Button size="sm" variant="ghost" onClick={() => openWaiting(p.uri)}>{copy.see}</Button>
        </div>
      ))}
      {agenda.length > 0 && (
        <div className="flex flex-col gap-2" aria-label={copy.coming}>
          {agenda.slice(0, 6).map((item) => (
            <button type="button" key={item.id} onClick={() => open(item)}
              className="flex items-center gap-3 p-3 bg-ink-900 border border-ink-700 rounded-xl text-left hover:border-ink-600 transition-colors">
              <span className="w-24 flex-shrink-0 text-xs text-ink-500">{dayText(item.start, lang)}</span>
              <span className={`flex-1 min-w-0 text-sm break-words ${item.kind === 'exam' ? 'text-ink-100 font-medium' : 'text-ink-300'}`}>{item.title}</span>
              {item.start.length > 10 && <span className="text-xs text-ink-500">{item.start.slice(11, 16)}</span>}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
