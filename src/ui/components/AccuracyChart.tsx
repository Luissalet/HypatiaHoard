import { useState } from 'react';
import type { PracticeSession } from '@/domain/models';
import { dayText, localDay } from '@/ui/shell/appData';

/** Right answers per day over the last weeks: one column per day with practice, its height the share that was right. */
export function AccuracyChart({ sessions, days = 28 }: { sessions: PracticeSession[]; days?: number }) {
  const [over, setOver] = useState<string | null>(null);
  const list = Array.from({ length: days }, (_, i) => { const d = new Date(); d.setDate(d.getDate() - (days - 1 - i)); return localDay(d); });
  const by: Record<string, { right: number; all: number }> = {};
  for (const s of sessions) {
    if (!s.finishedAt) continue;
    const day = localDay(new Date(s.finishedAt));
    const at = (by[day] ??= { right: 0, all: 0 });
    for (const a of s.answers) if (a.result) { at.all += 1; if (a.result === 'CORRECT') at.right += 1; }
  }
  const shown = over && by[over] ? over : [...list].reverse().find((d) => by[d]?.all);
  if (!shown) return null;
  const W = 740, H = 132, left = 42, step = (W - left - 14) / days;
  const y = (v: number) => 8 + (H - 8) * (1 - v);
  return (
    <figure className="grafico" data-look="data">
      <figcaption>{dayText(shown)}: {Math.round((100 * by[shown].right) / by[shown].all)} %, {by[shown].right} de {by[shown].all}</figcaption>
      <svg viewBox={`0 0 ${W} ${H + 20}`} role="img" aria-label="Acierto por día" onMouseLeave={() => setOver(null)}>
        {[0, 0.5, 1].map((v) => <g key={v}><line x1={left} x2={W} y1={y(v)} y2={y(v)} className="raya" /><text x={left - 6} y={y(v) + 4} textAnchor="end">{v * 100} %</text></g>)}
        {list.map((day, i) => {
          const at = by[day];
          return (
            <g key={day} onMouseEnter={() => setOver(day)}>
              <rect x={left + i * step} y={0} width={step} height={H} fill="transparent" />
              {at?.all ? <rect x={left + i * step + step * 0.22} width={step * 0.56} y={y(at.right / at.all)} height={H - y(at.right / at.all)} rx={1.5} className={day === shown ? 'barra on' : 'barra'} /> : null}
              {(days - 1 - i) % 7 === 0 && <text x={left + (i + 0.5) * step} y={H + 15} textAnchor="middle">{day.slice(8).replace(/^0/, '')}/{day.slice(5, 7).replace(/^0/, '')}</text>}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
