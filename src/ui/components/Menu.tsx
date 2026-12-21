import { useEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Icon } from './Icon';

export interface MenuItem { label: string; hint?: string; onSelect?: () => void; href?: string; danger?: boolean; disabled?: boolean; separator?: boolean }

/** A list of actions beside a point of the window: arrows to move, Esc to close, the focus goes back where it was. */
export function MenuAt({ x, y, items, onClose, label }: { x: number; y: number; items: MenuItem[]; onClose: () => void; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [place, setPlace] = useState({ left: x, top: y });
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const rect = box.current!.getBoundingClientRect();
    setPlace({ left: Math.max(6, Math.min(x, innerWidth - rect.width - 6)), top: Math.max(6, Math.min(y, innerHeight - rect.height - 6)) });
    box.current!.querySelector<HTMLElement>('[role=menuitem]')?.focus();
    const out = (e: Event) => { if (!box.current?.contains(e.target as Node)) onClose(); };
    addEventListener('pointerdown', out, true);
    return () => { removeEventListener('pointerdown', out, true); before?.focus?.({ preventScroll: true }); };
  }, []);
  const move = (step: number) => {
    const all = [...box.current!.querySelectorAll<HTMLElement>('[role=menuitem]:not([disabled])')];
    all[(all.indexOf(document.activeElement as HTMLElement) + step + all.length) % all.length]?.focus();
  };
  return createPortal(
    <div ref={box} className="h-menu h-suelto" role="menu" aria-label={label} style={place}
      onKeyDown={(e) => {
        if (e.key === 'Escape') { e.stopPropagation(); onClose(); } else if (e.key === 'ArrowDown') { e.preventDefault(); move(1); } else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
      }}>
      {items.map((item, i) => item.separator ? <hr key={i} /> : item.href ? (
        <a key={i} className="h-fila" role="menuitem" href={item.href} target="_blank" rel="noopener noreferrer" onClick={onClose}><span className="h-crece">{item.label}</span></a>
      ) : (
        <button key={i} type="button" className={`h-fila ${item.danger ? 'text-rose-400' : ''}`} role="menuitem" disabled={item.disabled}
          onClick={() => { onClose(); item.onSelect?.(); }}>
          <span className="h-crece">{item.label}</span>{item.hint && <small>{item.hint}</small>}
        </button>
      ))}
    </div>, document.body);
}

export function MenuButton({ items, label, children, className = 'h-btn h-btn-0 h-btn-i' }: { items: MenuItem[] | (() => MenuItem[]); label: string; children?: ReactNode; className?: string }) {
  const [at, setAt] = useState<{ x: number; y: number } | null>(null);
  return (
    <>
      <button type="button" className={className} aria-label={label} title={label} aria-haspopup="menu" aria-expanded={!!at}
        onClick={(e) => { e.stopPropagation(); const r = e.currentTarget.getBoundingClientRect(); setAt(at ? null : { x: r.right - 200, y: r.bottom + 4 }); }}>
        {children ?? <Icon n="more" />}
      </button>
      {at && <MenuAt {...at} label={label} items={typeof items === 'function' ? items() : items} onClose={() => setAt(null)} />}
    </>
  );
}
