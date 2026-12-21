import { useNavigate } from 'react-router-dom';
import { sessionRepo } from '@/data/repos';
import type { Question } from '@/domain/models';

const BOXES = ['Sin ver', 'Aprendiendo', 'Repasando', 'Casi lista', 'Dominada'];

function boxOf(q: Question): number {
  const interval = q.stats.interval ?? 0;
  if (q.stats.seen === 0) return 0;
  if (!q.stats.repetitions || interval <= 1) return 1;
  return interval <= 6 ? 2 : interval <= 21 ? 3 : 4;
}

/** How far each question has got, as one bar; each part starts a session with up to 20 of its questions. */
export function LeitnerBoxes({ subjectId, questions }: { subjectId: string; questions: Question[] }) {
  const navigate = useNavigate();
  const boxes = BOXES.map((_, i) => questions.filter((q) => boxOf(q) === i));
  const practise = async (pool: Question[]) => {
    const picked = [...pool].sort(() => Math.random() - 0.5).slice(0, 20);
    const session = await sessionRepo.create({ subjectId, mode: 'smart', questionIds: picked.map((q) => q.id) });
    navigate(`/practice/${session.id}`);
  };
  return (
    <div className="cajas" data-look="data">
      {boxes.map((pool, i) => pool.length > 0 && (
        <button key={i} type="button" style={{ flexGrow: pool.length, '--n': i } as React.CSSProperties} title={`Practicar ${BOXES[i].toLowerCase()}`} onClick={() => void practise(pool)}>
          <i /><b>{pool.length}</b><span>{BOXES[i]}</span>
        </button>
      ))}
    </div>
  );
}
