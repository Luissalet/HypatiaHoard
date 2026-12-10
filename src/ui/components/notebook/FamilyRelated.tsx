import { useEffect } from 'react';
import type { DetailedHTMLProps, HTMLAttributes } from 'react';
import { familyAddress, familyLanguage } from '@/ui/components/FamilyAddress';

type HoardRelatedProps = DetailedHTMLProps<HTMLAttributes<HTMLElement>, HTMLElement> & {
  uri?: string;
  limit?: string;
  'item-title'?: string;
  'data-private'?: string;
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

export function FamilyRelated({ sourceId, title, isPrivate }: { sourceId: string; title: string; isPrivate: boolean }) {
  useEffect(() => { void loadRelatedElement(); }, []);
  return <hoard-related id={`related-${sourceId}`} uri={familyAddress('document', sourceId)} item-title={title}
    data-private={isPrivate ? '' : undefined} lang={familyLanguage()} limit="6" />;
}
