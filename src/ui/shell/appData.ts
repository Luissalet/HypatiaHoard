/** The numbers the frame and the front page share: per subject, what is due, what was never seen and how it is going. */
import { create } from 'zustand';
import { db } from '@/data/db';
import { isHoardMode } from '@/data/hoardMode';
import { hoardJson } from '@/data/hoardClient';
import type { PracticeSession } from '@/domain/models';

export interface SubjectNumbers {
  total: number; due: number; unseen: number; seen: number; correct: number; toGrade: number; last: string | null;
  topics: { id: string; title: string; total: number; seen: number; correct: number; due: number }[];
}
export interface AgendaItem { id: string; title: string; start: string; kind: string; detail?: string; url?: string; priority?: string }

interface AppData {
  numbers: Record<string, SubjectNumbers>;
  open: PracticeSession[];
  exams: Record<string, string>;
  agenda: AgendaItem[];
  proposals: { uri: string; title: string; pending: number }[];
  loaded: boolean;
  refresh: () => Promise<void>;
}

export const localDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

export function daysTo(day: string): number {
  return Math.round((new Date(`${day.slice(0, 10)}T00:00:00`).getTime() - new Date(`${localDay()}T00:00:00`).getTime()) / 86400000);
}

export function dayText(day: string): string {
  return new Date(`${day.slice(0, 10)}T12:00:00`).toLocaleDateString('es-ES', { weekday: 'short', day: 'numeric', month: 'short' }).replace(/[.,]/g, '');
}

export function inDays(n: number): string {
  return n < 0 ? 'pasado' : n === 0 ? 'hoy' : n === 1 ? 'mañana' : `${n} días`;
}

/** Questions of these subjects to review now: overdue first, then the ones never seen. */
export async function dueQuestions(subjectIds: string[], limit = 60): Promise<string[]> {
  const today = localDay();
  const all = await db.questions.where('subjectId').anyOf(subjectIds).toArray();
  const due = all.filter((q) => q.stats.nextReviewAt && q.stats.nextReviewAt.slice(0, 10) <= today)
    .sort((a, b) => a.stats.nextReviewAt!.localeCompare(b.stats.nextReviewAt!));
  return due.slice(0, limit).map((q) => q.id);
}

let running: Promise<void> | null = null;

export const useAppData = create<AppData>((set) => ({
  numbers: {}, open: [], exams: {}, agenda: [], proposals: [], loaded: false,
  refresh: () => {
    running ??= (async () => {
      const today = localDay();
      const [questions, topics, sessions, deliverables, subjects] = await Promise.all([
        db.questions.toArray(), db.topics.toArray(), db.sessions.toArray(), db.deliverables.toArray(), db.subjects.toArray()]);
      const numbers: Record<string, SubjectNumbers> = {};
      for (const s of subjects) numbers[s.id] = { total: 0, due: 0, unseen: 0, seen: 0, correct: 0, toGrade: 0, last: null, topics: [] };
      const perTopic = new Map<string, SubjectNumbers['topics'][number]>();
      for (const t of [...topics].sort((a, b) => a.order - b.order)) {
        const row = { id: t.id, title: t.title, total: 0, seen: 0, correct: 0, due: 0 };
        perTopic.set(t.id, row);
        numbers[t.subjectId]?.topics.push(row);
      }
      for (const q of questions) {
        const n = numbers[q.subjectId];
        if (!n) continue;
        const due = !!q.stats.nextReviewAt && q.stats.nextReviewAt.slice(0, 10) <= today;
        for (const row of [n, perTopic.get(q.topicId)]) if (row) { row.total += 1; row.seen += q.stats.seen; row.correct += q.stats.correct; if (due) row.due += 1; }
        if (!q.stats.seen) n.unseen += 1;
        if (q.stats.lastSeenAt && (!n.last || q.stats.lastSeenAt > n.last)) n.last = q.stats.lastSeenAt;
      }
      for (const s of sessions) if (s.finishedAt && numbers[s.subjectId]) numbers[s.subjectId].toGrade += s.answers.filter((a) => a.result === null).length;
      const open = sessions.filter((s) => !s.finishedAt && s.questionIds.length > 0).sort((a, b) => b.createdAt.localeCompare(a.createdAt));

      const exams: Record<string, string> = {};
      let agenda: AgendaItem[] = [];
      let proposals: AppData['proposals'] = [];
      for (const d of deliverables) if (d.type === 'exam' && d.dueDate && d.dueDate >= today && (!exams[d.subjectId] || d.dueDate < exams[d.subjectId])) exams[d.subjectId] = d.dueDate;
      for (const s of subjects) if (s.examDate && s.examDate >= today) exams[s.id] = s.examDate;
      if (isHoardMode()) {
        const { localIdsFor } = await import('@/data/hoardSync');
        const local = (id: string) => localIdsFor('subject', id).find((x) => numbers[x]) ?? id;
        const [day, kept] = await Promise.all([
          hoardJson<{ exams: Record<string, string>; items: AgendaItem[] }>('/study/today').catch(() => null),
          hoardJson<{ proposals: { uri: string; title: string; counts: { pending: number } }[] }>('/family/proposals').catch(() => null)]);
        if (day) { agenda = day.items; for (const [id, when] of Object.entries(day.exams)) if (when >= today) exams[local(id)] = when; }
        if (kept) {
          proposals = kept.proposals.filter((p) => p.counts.pending > 0)
            .map((p) => ({ uri: `/subject/${local(p.uri.split('/').pop()!)}?tab=questions`, title: p.title, pending: p.counts.pending }));
        }
      }
      if (!agenda.length) {
        const names = Object.fromEntries(subjects.map((s) => [s.id, s.name]));
        agenda = [
          ...Object.entries(exams).map(([id, when]) => ({ id: `exam:${id}`, title: `Examen: ${names[id]}`, start: when, kind: 'exam' })),
          ...deliverables.filter((d) => d.type !== 'exam' && d.dueDate && d.dueDate >= today && !['done', 'submitted'].includes(d.status))
            .map((d) => ({ id: d.id, title: `${names[d.subjectId] ?? ''}: ${d.name}`, start: d.dueDate!, kind: 'deadline' }))].sort((a, b) => a.start.localeCompare(b.start));
      }
      set({ numbers, open, exams, agenda, proposals, loaded: true });
    })().finally(() => { running = null; });
    return running;
  },
}));
