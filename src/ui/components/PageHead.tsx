import type { ReactNode, Ref } from 'react';
import { Icon } from './Icon';

/** The tool bar of a page: where it goes back to (only when it hangs from another page), its name and its actions. */
export function PageHead({ title, onBack, children, headRef, tabIndex }: { title: ReactNode; onBack?: () => void; children?: ReactNode; headRef?: Ref<HTMLElement>; tabIndex?: number }) {
  return (
    <header ref={headRef} tabIndex={tabIndex} className="h-herr cabeza">
      {onBack && <button type="button" className="h-btn h-btn-0 h-btn-i" aria-label="Volver" title="Volver" onClick={onBack}><Icon n="back" /></button>}
      <h1 className="h-crece truncate text-lg font-semibold">{title}</h1>
      {children}
    </header>
  );
}
