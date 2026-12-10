/**
 * familyLinks.ts
 *
 * «Enlaces de la familia»: the shared browser script (served by the local server at /api/family/uri-links.js) turns
 * every hoard://app/type/id written in a text into a compact link «app · título» that opens the exact place in the
 * app that owns it. Loaded once, on demand; without the server route nothing changes.
 */

import { useEffect, type RefObject } from 'react';
import { useHoardDetection } from '@/data/hoardMode';
import { familyLanguage } from '@/ui/components/FamilyAddress';

interface LinksHandle { refresh?: () => void; disconnect?: () => void }
interface LinksModule { enhance: (root: Element | ShadowRoot, options?: Record<string, unknown>) => LinksHandle | undefined }

// Built at runtime so the bundler leaves it alone: the server serves it, the build does not.
const LINKS_SRC = ['', 'api', 'family', 'uri-links.js'].join('/');
let loading: Promise<LinksModule | null> | null = null;

export function loadFamilyLinks(): Promise<LinksModule | null> {
  if (!loading) {
    loading = import(/* @vite-ignore */ LINKS_SRC)
      .then((mod: Partial<LinksModule>) => (typeof mod?.enhance === 'function' ? (mod as LinksModule) : null))
      .catch(() => { loading = null; return null; });
  }
  return loading;
}

/** Attach once per container; the shared handle watches for newly rendered read-only text. */
export function useFamilyLinks(ref: RefObject<HTMLElement>, content: string): void {
  const detection = useHoardDetection();
  useEffect(() => {
    const el = ref.current;
    if (detection !== 'on' || !el || !/hoard:\/\//i.test(content)) return;
    let cancelled = false;
    let handle: LinksHandle | undefined;
    void loadFamilyLinks().then((links) => {
      if (!links || cancelled || !el.isConnected) return;
      handle = links.enhance(el, { lang: familyLanguage() });
    });
    return () => {
      cancelled = true;
      handle?.disconnect?.();
    };
  }, [ref, content, detection]);
}
