/**
 * familyLinks.ts
 *
 * «Enlaces de la familia»: the shared browser script (served by the local server at /api/family/uri-links.js) turns
 * every hoard://app/type/id written in a text into a compact link «app · título» that opens the exact place in the
 * app that owns it. Loaded once, on demand; without the server route nothing changes.
 */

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

/** Link the hoard:// addresses under `el` (and whatever is added to it later). Safe to call on every render. */
export function enhanceFamilyLinks(el: HTMLElement | null): void {
  if (!el) return;
  void loadFamilyLinks().then((links) => {
    if (!links || !el.isConnected) return;
    try { links.enhance(el, { lang: 'es' })?.refresh?.(); } catch { /* the text stays as it is */ }
  });
}
