/**
 * CitationChip.tsx
 *
 * Citation chips ([n]) and the popover they open: source title, page,
 * snippet, the indexed notebook passage, and the PDF page when stored locally.
 */

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { hoardJson, type Citation } from '@/data/hoardClient';
import { useNotebook } from './NotebookContext';

// ─── Chip ────────────────────────────────────────────────────────────────────

interface CitationChipProps {
  citation: Citation;
  /** Show filename + page next to the number. */
  detailed?: boolean;
}

export function CitationChip({ citation, detailed = false }: CitationChipProps) {
  const { showCitation } = useNotebook();
  const english = navigator.language.toLowerCase().startsWith('en');
  const label = citation.title || citation.filename || (english ? 'Source' : 'Fuente');
  const page = citation.page ? ` · ${english ? 'p.' : 'pág.'} ${citation.page}` : '';
  return (
    <button
      type="button"
      onClick={(e) => showCitation(citation, e.currentTarget.getBoundingClientRect())}
      title={label + page}
      className="inline-flex items-center gap-1 max-w-full px-1.5 py-0.5 rounded-md text-[11px] font-medium font-body border bg-amber-500/10 text-amber-400 border-amber-500/30 hover:bg-amber-500/20 transition-colors"
    >
      <span className="font-mono">{citation.n}</span>
      {detailed && (
        <span className="truncate text-ink-300 font-normal">
          {label}{page}
        </span>
      )}
    </button>
  );
}

/** Row of chips, deduplicated by n. */
export function CitationList({ citations, detailed = true }: { citations: Citation[]; detailed?: boolean }) {
  const seen = new Set<number>();
  const unique = citations.filter((c) => (seen.has(c.n) ? false : (seen.add(c.n), true)));
  if (unique.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-1.5 mt-2">
      {unique.map((c) => (
        <CitationChip key={c.n} citation={c} detailed={detailed} />
      ))}
    </div>
  );
}

// ─── Popover ─────────────────────────────────────────────────────────────────

interface CitationPopoverProps {
  citation: Citation;
  anchor: DOMRect;
  onClose: () => void;
}

const POPOVER_WIDTH = 320;

export function CitationPopover({ citation, anchor, onClose }: CitationPopoverProps) {
  const { findLocalPdf, openPdf } = useNotebook();
  const navigate = useNavigate();
  const english = navigator.language.toLowerCase().startsWith('en');
  const [opening, setOpening] = useState(false);
  const [failed, setFailed] = useState(false);
  const request = useRef<AbortController>();
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => () => request.current?.abort(), []);

  async function openInNotebook() {
    const controller = new AbortController();
    request.current = controller;
    setOpening(true);
    setFailed(false);
    try {
      const result = await hoardJson<{ sourceId: string; chunkId: number | null }>('/notebook/library/citation-target', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_id: citation.sourceId, page: citation.page, excerpt: citation.snippet }),
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      const chunk = result.chunkId === null ? '' : `?chunk=${result.chunkId}`;
      onClose();
      navigate(`/open/source/${encodeURIComponent(result.sourceId)}${chunk}`);
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      if (!controller.signal.aborted) setOpening(false);
    }
  }
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: anchor.bottom + 6, left: anchor.left });

  useLayoutEffect(() => {
    const el = ref.current;
    const h = el?.offsetHeight ?? 160;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const left = Math.max(8, Math.min(anchor.left, vw - POPOVER_WIDTH - 8));
    const below = anchor.bottom + 6;
    const top = below + h > vh - 8 ? Math.max(8, anchor.top - h - 6) : below;
    setPos({ top, left });
  }, [anchor, failed]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    window.addEventListener('resize', onClose);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('resize', onClose);
    };
  }, [onClose]);

  const local = findLocalPdf(citation.filename);
  const page = citation.page ?? 1;

  return (
    <>
      <div className="fixed inset-0 z-40" onClick={onClose} />
      <div
        ref={ref}
        role="dialog"
        lang={english ? 'en' : 'es'}
        aria-label={english ? 'Citation' : 'Cita'}
        style={{ top: pos.top, left: pos.left, width: POPOVER_WIDTH, maxWidth: 'calc(100vw - 16px)' }}
        className="fixed z-50 bg-ink-800 border border-ink-600 rounded-xl shadow-2xl p-3 animate-fade-in"
      >
        <div className="flex items-start gap-2">
          <span className="font-mono text-[11px] px-1.5 py-0.5 rounded-md bg-amber-500/15 text-amber-400 border border-amber-500/30 flex-shrink-0">
            {citation.n}
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-sm text-ink-100 font-medium leading-snug break-words">
              {citation.title || citation.filename || (english ? 'Source' : 'Fuente')}
            </p>
            <p className="text-xs text-ink-500 mt-0.5 truncate">
              {citation.title && citation.filename ? `${citation.filename} · ` : ''}
              {citation.page ? `${english ? 'p.' : 'pág.'} ${citation.page}` : english ? 'no page' : 'sin página'}
            </p>
          </div>
        </div>
        {citation.snippet && (
          <p className="mt-2 text-xs text-ink-300 leading-relaxed border-l-2 border-amber-500/40 pl-2 max-h-40 overflow-y-auto whitespace-pre-line">
            {citation.snippet}
          </p>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-x-3">
          {citation.sourceId && (
            <button type="button" disabled={opening} onClick={() => void openInNotebook()}
              className="py-2 text-xs font-medium text-amber-400 hover:text-amber-300 disabled:opacity-70">
              {opening ? (english ? 'Opening…' : 'Abriendo…') : english ? 'Open in notebook' : 'Ver en el cuaderno'}
            </button>
          )}
          {local ? (
            <button
              type="button"
              onClick={() => { openPdf(local, page); onClose(); }}
              className="py-2 text-xs font-medium text-amber-400 hover:text-amber-300 transition-colors"
            >
              {english ? `Open PDF at p. ${page}` : `Abrir PDF en pág. ${page}`}
            </button>
          ) : null}
          <button type="button" onClick={onClose} className="ml-auto py-2 text-xs text-ink-300 hover:text-ink-100">
            {english ? 'Close' : 'Cerrar'}
          </button>
        </div>
        {!local && citation.filename?.toLowerCase().endsWith('.pdf') && (
          <p className="text-[11px] text-ink-300">
            {english ? 'PDF unavailable on this device' : 'PDF no guardado en este dispositivo'}
          </p>
        )}
        {failed && <p role="alert" className="mt-1 text-xs text-ink-300">
          {english ? 'The citation could not be opened.' : 'No se ha podido abrir la cita.'}
        </p>}
      </div>
    </>
  );
}
