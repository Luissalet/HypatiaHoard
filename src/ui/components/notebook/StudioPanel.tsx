import { Icon } from '@/ui/components/Icon';
/**
 * StudioPanel.tsx
 *
 * "Estudio" tab: launch generation jobs (guides, FAQ, glossary, timeline,
 * mind map, audio overview), follow their progress (GET /api/notebook/studio/{id}
 * every 2 s until done/error) and browse the generated items.
 */

import { CopyFamilyAddress, familyAddress, familyCopy, useFamilyArrival, hoardThing } from '@/ui/components/FamilyAddress';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Select, EmptyState } from '@/ui/components';
import {
  createStudioItem, listStudioItems, pollStudioItem, deleteStudioItem, getStudioItem,
  type StudioItem, type StudioKind,
} from '@/data/hoardClient';
import { useNotebook } from './NotebookContext';
import { StudioItemView, STUDIO_KINDS, studioKindLabel } from './StudioItemView';

function sortItems(items: StudioItem[]): StudioItem[] {
  return [...items].sort((a, b) => (b.createdAt ?? '').localeCompare(a.createdAt ?? ''));
}

interface StudioPanelProps {
  /** Opened from an address (Open by URI): the generated item to show. */
  focusItem?: string | null;
}

export function StudioPanel({ focusItem }: StudioPanelProps = {}) {
  const { serverSubjectId, topics, caps, serverTopicId } = useNotebook();
  const [items, setItems] = useState<StudioItem[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(focusItem ?? null);
  const [topicId, setTopicId] = useState('');
  const [instructions, setInstructions] = useState('');
  const [starting, setStarting] = useState<StudioKind | null>(null);
  const [error, setError] = useState<string | null>(null);

  const polling = useRef(new Map<string, AbortController>());
  const [arrivalTarget, setArrivalTarget] = useState<HTMLElement | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  const upsert = useCallback((item: StudioItem) => {
    setItems((prev) => {
      const list = prev ?? [];
      const i = list.findIndex((x) => x.id === item.id);
      if (i === -1) return sortItems([item, ...list]);
      const next = [...list];
      next[i] = { ...next[i], ...item };
      return next;
    });
  }, []);

  const follow = useCallback((id: string) => {
    if (!id || polling.current.has(id)) return;
    const ctrl = new AbortController();
    polling.current.set(id, ctrl);
    pollStudioItem(id, upsert, ctrl.signal)
      .catch(() => { /* aborted or network: the list shows the last state */ })
      .finally(() => polling.current.delete(id));
  }, [upsert]);

  // Load list; resume polling of unfinished jobs
  useEffect(() => {
    let cancelled = false;
    listStudioItems(serverSubjectId)
      .then((list) => {
        if (cancelled) return;
        const sorted = sortItems(list);
        setItems(sorted);
        setSelectedId((cur) => (cur && sorted.some((x) => x.id === cur) ? cur : null)
          ?? sorted.find((x) => x.status === 'done')?.id ?? sorted[0]?.id ?? null);
        list.filter((x) => x.status === 'queued' || x.status === 'running').forEach((x) => follow(x.id));
      })
      .catch((e) => { if (!cancelled) { setItems([]); setError(e instanceof Error ? e.message : String(e)); } });
    return () => { cancelled = true; };
  }, [serverSubjectId, follow]);

  // Stop polling on unmount
  useEffect(() => {
    const map = polling.current;
    return () => { map.forEach((c) => c.abort()); map.clear(); };
  }, []);

  const start = async (kind: StudioKind) => {
    setStarting(kind);
    setError(null);
    try {
      const item = await createStudioItem({
        subject: serverSubjectId,
        kind,
        topic: topicId ? serverTopicId(topicId) : undefined,
        instructions: instructions.trim() || undefined,
      });
      if (!item.title) item.title = studioKindLabel(kind);
      if (!item.createdAt) item.createdAt = new Date().toISOString();
      upsert(item);
      setSelectedId(item.id);
      if (item.status !== 'done' && item.status !== 'error') follow(item.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(null);
    }
  };

  const remove = async (item: StudioItem) => {
    if (!confirm(`¿Borrar "${item.title || studioKindLabel(item.kind)}"?`)) return;
    try {
      polling.current.get(item.id)?.abort();
      await deleteStudioItem(item.id);
      setItems((prev) => (prev ?? []).filter((x) => x.id !== item.id));
      setSelectedId((cur) => (cur === item.id ? null : cur));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const selected = items?.find((x) => x.id === selectedId) ?? null;

  const announcement = useFamilyArrival(arrivalTarget, selected ? selected.title || studioKindLabel(selected.kind) : '');
  const missing = focusItem && selectedId === focusItem && items !== null && !selected;

  // The list endpoint may return summaries only: fetch the full item on selection
  const needsFull = !!selected && selected.status === 'done' && !selected.content && selected.data == null;
  useEffect(() => {
    if (!needsFull || !selectedId) return;
    let cancelled = false;
    setDetailError(null);
    getStudioItem(selectedId)
      .then((full) => { if (!cancelled) upsert(full); })
      .catch(() => { if (!cancelled) setDetailError(selectedId); });
    return () => { cancelled = true; };
  }, [needsFull, selectedId, upsert, retry]);

  return (
    <div className="con-lista">
      <aside className="crear">
        <h2>Crear</h2>
        <Select className="w-full" value={topicId} onChange={(e) => setTopicId(e.target.value)} aria-label="Tema">
          <option value="">Toda la asignatura</option>
          {topics.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
        </Select>
        <textarea className="h-campo w-full" value={instructions} onChange={(e) => setInstructions(e.target.value)} rows={2} aria-label="Indicaciones" placeholder="Indicaciones, si quieres" />
        <div className="formatos">
          {STUDIO_KINDS.map(({ kind, label, hint }) => (
            <button key={kind} type="button" className="h-fila" onClick={() => void start(kind)} disabled={!caps.llm || !!starting}
              title={kind === 'podcast' && caps.llm && !caps.tts ? 'Sin voz, solo el guion' : hint}>
              <Icon n={starting === kind ? 'sync' : 'plus'} /><span className="h-crece">{label}</span>
              {kind === 'podcast' && caps.llm && !caps.tts && <small>solo guion</small>}
            </button>
          ))}
        </div>
        {!caps.llm && <p className="text-xs text-ink-500">Hace falta un modelo de texto. También puedes pedírselo a tu asistente.</p>}
        {error && <p className="text-xs text-rose-400" role="alert">{error}</p>}
        {!!items?.length && <h2>Hecho</h2>}
        <div data-testid="studio-items">
          {items?.map((it) => (
            <button key={it.id} type="button" className="h-fila" data-studio-item={it.id} {...hoardThing('studio', it.id, it.title || studioKindLabel(it.kind))}
              onClick={() => setSelectedId(it.id)} aria-current={it.id === selectedId ? 'true' : undefined}>
              <span className="h-crece">{it.title || studioKindLabel(it.kind)}</span>
              <small className={it.status === 'error' ? 'text-rose-400' : ''}>{it.status === 'error' ? 'Error' : it.status !== 'done' ? 'Haciendo…' : studioKindLabel(it.kind)}</small>
            </button>
          ))}
        </div>
      </aside>
      <div className="min-w-0">
      {/* Items */}
      <span className="sr-only" role="status">{announcement}</span>
      {missing && <p role="status" className="text-sm text-ink-300">{familyCopy().missing}</p>}
      {items === null && <p className="text-sm text-ink-500">Cargando…</p>}
      {items && items.length === 0 && (
        <EmptyState title="Nada hecho todavía" description="Guías, resúmenes, tarjetas o un audio a partir de tus fuentes." />
      )}
      {items && items.length > 0 && (
          <section ref={selected && selected.id === focusItem ? setArrivalTarget : undefined}
            tabIndex={selected && selected.id === focusItem ? -1 : undefined}
            className="p-4">
            {selected ? (
              <>
                <StudioItemView item={selected} onDelete={() => void remove(selected)} />
                {needsFull && detailError === selected.id && (
                  <div className="flex flex-wrap items-center gap-2 text-sm text-rose-400" role="status">
                    {familyCopy().failed}
                    <Button size="sm" variant="ghost" onClick={() => setRetry((n) => n + 1)}>{familyCopy().retry}</Button>
                  </div>
                )}
                {selected.status === 'done' && <div className="mt-4">
                  <CopyFamilyAddress uri={familyAddress('studio', selected.id)} />
                </div>}
              </>
            ) : (
              <p className="text-sm text-ink-500">Selecciona un elemento.</p>
            )}
          </section>
      )}
      </div>
    </div>
  );
}
