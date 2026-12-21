import { createElement, useEffect, useState, type RefObject } from 'react';
import { syncNow, serverIdFor } from '@/data/hoardSync';
import { familyAddress } from './FamilyAddress';

interface ProposalStore { subscribe: (fn: () => void) => () => void; pending: unknown[] }
interface ProposalsApi {
  watch: (root: Element, options: { uri: string }) => { disconnect: () => void };
  store: (uri: string) => ProposalStore;
}

const SCRIPT = '/api/family/proposals.js';
let loading: Promise<ProposalsApi> | null = null;

/** The shared element of the family, loaded once from the local server. */
function loadProposals(): Promise<ProposalsApi> {
  loading ??= import(/* @vite-ignore */ new URL(SCRIPT, window.location.origin).href)
    .then((m) => m.default as ProposalsApi)
    .catch((error) => { loading = null; throw error; });
  return loading;
}

/** Where a change of this subject shows: spread on the element that paints it. */
export function proposalPlace(list: 'questions' | 'topics' | 'concepts' | 'deliverables', id?: string, field?: string): Record<string, string> {
  const kind = { questions: 'question', topics: 'topic', concepts: 'keyConcept', deliverables: 'deliverable' } as const;
  return { 'data-proposal-path': [list, id && serverIdFor(kind[list], id), field].filter(Boolean).join('/') };
}

/**
 * The changes an agent proposes for a subject: a summary where it is mounted, and each change beside the question, topic or
 * concept it touches inside `root`. What is kept arrives through the ordinary sync.
 */
export function SubjectProposals({ subjectId, root }: { subjectId: string; root: RefObject<HTMLElement> }) {
  const uri = familyAddress('subject', serverIdFor('subject', subjectId));
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let watcher: { disconnect: () => void } | null = null;
    let gone = false;
    loadProposals().then((api) => {
      if (gone) return;
      setReady(true);
      if (root.current) watcher = api.watch(root.current, { uri });
    }).catch(() => { /* an older server: the subject works as always */ });
    const applied = () => { void syncNow(); };
    document.addEventListener('hoard-proposal-applied', applied);
    return () => { gone = true; watcher?.disconnect(); document.removeEventListener('hoard-proposal-applied', applied); };
  }, [uri, root]);

  return ready ? createElement('hoard-proposal', { uri, class: 'proposals' }) : null;
}
