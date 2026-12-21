/** Opens a practice session with exactly these questions (local ids), created on the server so every device has it. */
import { db } from './db';
import { hoardJson } from './hoardClient';
import { isHoardMode } from './hoardMode';
import { sessionRepo } from './repos';

export async function startSelection(questionIds: string[]): Promise<string> {
  if (!isHoardMode()) {
    const first = await db.questions.get(questionIds[0]);
    const subjectIds = [...new Set((await db.questions.bulkGet(questionIds)).map((q) => q?.subjectId).filter(Boolean))] as string[];
    const session = await sessionRepo.create({ subjectId: first!.subjectId, subjectIds, mode: 'smart', questionIds });
    return session.id;
  }
  const { syncNow, serverIdFor, localIdsFor } = await import('./hoardSync');
  await syncNow();
  const { session } = await hoardJson<{ session: { id: string } }>('/study/selection', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question_ids: questionIds.map((id) => serverIdFor('question', id)) }),
  });
  await syncNow();
  for (const id of [...localIdsFor('session', session.id), session.id]) if (await db.sessions.get(id)) return id;
  throw new Error('La sesión no ha llegado a este equipo.');
}
