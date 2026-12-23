import { serverRecordId } from '@/data/copilotCore';
import { isRecordKind } from '@/data/hoardSyncCore';
import { useEffect, useRef, useState } from 'react';

const COPY = {
  es: {
    arrived: (title: string) => `Abierto desde la familia: ${title}`,
    copy: 'Copiar dirección',
    copied: 'Dirección copiada',
    copyError: 'No se ha podido copiar la dirección.',
    related: (count: number) => `Relacionado (${count})`,
    opening: 'Abriendo el elemento…',
    missing: 'Este elemento ya no está',
    missingPassage: 'Este fragmento ya no está',
    unsupported: 'No hay enlace al sitio exacto de este elemento.',
    failed: 'No se ha podido abrir el elemento.',
    home: 'Ir a la lista',
    retry: 'Reintentar',
    conversation: 'Conversación',
    message: 'Mensaje',
    session: 'Sesión de estudio',
  },
  en: {
    arrived: (title: string) => `Opened from the family: ${title}`,
    copy: 'Copy address',
    copied: 'Address copied',
    copyError: 'Could not copy the address.',
    related: (count: number) => `Related (${count})`,
    opening: 'Opening the item…',
    missing: 'This item is no longer available',
    missingPassage: 'This passage is no longer available',
    unsupported: 'There is no link to the exact place for this item.',
    failed: 'Could not open the item.',
    home: 'Go to the list',
    retry: 'Retry',
    conversation: 'Conversation',
    message: 'Message',
    session: 'Study session',
  },
};

export function familyLanguage(): 'es' | 'en' {
  return document.documentElement.lang.toLowerCase().startsWith('en') ? 'en' : 'es';
}

export function familyCopy() {
  return COPY[familyLanguage()];
}

export function familyAddress(kind: string, id: string): string {
  return `hoard://hypatia/${kind}/${encodeURIComponent(id)}`;
}

const MATERIAL: Record<string, string> = { document: 'document', deliverable: 'deadline', subject: 'card', exam: 'card', question: 'card', concept: 'text', studio: 'text' };

/** What a row is, for the gestures every app shares (peek, palette, drag, tray). The record may have another id on this device. */
export function hoardThing(kind: string, id: string, title: string) {
  const real = isRecordKind(kind) ? serverRecordId(kind, id) : id;
  return { 'data-hoard-thing': familyAddress(kind, real), 'data-hoard-type': MATERIAL[kind], 'data-hoard-title': title };
}

/** Focus and mark the loaded destination once. Clearing the mark leaves the keyboard position intact. */
export function useFamilyArrival(target: HTMLElement | null, title: string) {
  const [announcement, setAnnouncement] = useState('');
  useEffect(() => {
    if (!target || !title) {
      setAnnouncement('');
      return;
    }
    const frame = requestAnimationFrame(() => {
      const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
      target.dataset.hoardArrived = '';
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: 'center', inline: 'nearest', behavior: reduce ? 'instant' : 'smooth' });
      setAnnouncement(familyCopy().arrived(title));
    });
    const timer = window.setTimeout(() => { delete target.dataset.hoardArrived; }, 4000);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
      delete target.dataset.hoardArrived;
    };
  }, [target, title]);
  return announcement;
}

export function CopyFamilyAddress({ uri }: { uri: string }) {
  const [status, setStatus] = useState('');
  const latest = useRef(uri);
  latest.current = uri;
  const copy = familyCopy();

  async function copyAddress() {
    try {
      await navigator.clipboard.writeText(uri);
      if (latest.current === uri) setStatus(copy.copied);
    } catch {
      if (latest.current === uri) setStatus(copy.copyError);
    }
  }

  return (
    <>
      <button type="button" className="text-xs text-amber-400 underline rounded hover:text-amber-300"
        onClick={() => void copyAddress()}>
        {copy.copy}
      </button>
      <span className="sr-only" role="status">{status}</span>
    </>
  );
}
