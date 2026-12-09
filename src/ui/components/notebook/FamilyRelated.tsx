/**
 * FamilyRelated.tsx
 *
 * «Relacionado en la familia» for one notebook source: the shared <hoard-related> element, served by the local
 * server (/api/family/related.js). The page sends only the source's memory URI and title; the server builds the
 * question from the indexed source and fixes the scope (personal sphere), so nothing of the text leaves the page.
 */

import { useEffect } from 'react';
import type { DetailedHTMLProps, HTMLAttributes } from 'react';

type HoardRelatedProps = DetailedHTMLProps<HTMLAttributes<HTMLElement>, HTMLElement> & {
  uri?: string;
  limit?: string;
  'item-title'?: string;
};

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace JSX {
    interface IntrinsicElements {
      'hoard-related': HoardRelatedProps;
    }
  }
}

// Built at runtime so the bundler leaves it alone: the server serves it, the build does not.
const ELEMENT_SRC = ['', 'api', 'family', 'related.js'].join('/');
let loading: Promise<unknown> | null = null;

export function loadRelatedElement(): Promise<unknown> {
  if (!loading) loading = import(/* @vite-ignore */ ELEMENT_SRC).catch(() => { loading = null; });
  return loading;
}

/** The memory URI of a notebook source (the importer's form). */
export function sourceUri(sourceId: string): string {
  return `hoard://hypatia/document/${encodeURIComponent(sourceId)}`;
}

export function FamilyRelated({ sourceId, title }: { sourceId: string; title: string }) {
  useEffect(() => { void loadRelatedElement(); }, []);
  return <hoard-related id={`related-${sourceId}`} uri={sourceUri(sourceId)} item-title={title} lang="es" limit="6" />;
}
