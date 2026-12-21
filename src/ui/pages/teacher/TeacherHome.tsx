/** Rol Profesor: Clases · Exámenes · Rúbricas · Entregas · Análisis. */

import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Tabs } from '@/ui/components';
import { useStore } from '@/ui/store';
import { ClassesTab } from './ClassesTab';
import { TeacherExamsTab } from './TeacherExamsTab';
import { RubricsTab } from './RubricsTab';
import { BatchesTab } from './BatchesTab';
import { AnalysisTab } from './AnalysisTab';
import { TeacherHeader } from './shared';

const TABS = [
  { id: 'clases', label: 'Clases' },
  { id: 'examenes', label: 'Exámenes' },
  { id: 'rubricas', label: 'Rúbricas' },
  { id: 'entregas', label: 'Entregas' },
  { id: 'analisis', label: 'Análisis' },
];

export function TeacherHome() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.id === params.get('tab')) ? params.get('tab')! : 'clases';
  const loadSubjects = useStore((s) => s.loadSubjects);
  useEffect(() => { void loadSubjects(); }, [loadSubjects]);
  return (
    <div className="text-ink-100">
      <TeacherHeader title="Profesor" back="/" />
      <Tabs tabs={TABS} active={tab} onChange={(id) => setParams({ tab: id }, { replace: true })} />
      <main className="flex flex-col gap-4 p-3">
        {tab === 'clases' && <ClassesTab />}
        {tab === 'examenes' && <TeacherExamsTab />}
        {tab === 'rubricas' && <RubricsTab />}
        {tab === 'entregas' && <BatchesTab />}
        {tab === 'analisis' && <AnalysisTab />}
      </main>
    </div>
  );
}
