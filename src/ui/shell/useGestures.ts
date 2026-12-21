import { useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { sessionRepo } from '@/data/repos';
import { localIdsFor } from '@/data/hoardSync';
import { useStore } from '@/ui/store';

interface Thing { uri: string; app: string; kind: string; id: string; title: string }
interface Action { id: string; title: { es: string; en: string }; icon?: string; keywords?: string; when?: (things: Thing[]) => boolean; run: (things: Thing[]) => void }

const only = (kind: string) => (things: Thing[]) => things.length === 1 && things[0].app === 'hypatia' && things[0].kind === kind;
const none = (things: Thing[]) => !things.length;

/** Gives the gestures every app shares (Space, Ctrl K, drag, the tray) what this app can do with what is selected. */
export function useGestures({ answering, newSubject }: { answering: boolean; newSubject: () => void }) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const subjects = useStore((s) => s.subjects);
  useEffect(() => {
    const local = (thing: Thing) => localIdsFor('subject', thing.id).find((id) => subjects.some((s) => s.id === id)) ?? thing.id;
    const actions: Action[] = [
      { id: 'practice', title: { es: 'Practicar', en: 'Practise' }, icon: 'play', keywords: 'estudiar repasar study', when: only('subject'), run: ([t]) => navigate(`/subject/${local(t)}?tab=practice`) },
      { id: 'notebook', title: { es: 'Abrir el cuaderno', en: 'Open the notebook' }, icon: 'document', keywords: 'fuentes sources', when: only('subject'), run: ([t]) => navigate(`/subject/${local(t)}/notebook`) },
      { id: 'exam', title: { es: 'Hacer el examen', en: 'Take the exam' }, icon: 'play', when: only('exam'), run: ([t]) => {
        const exam = useStore.getState().exams.find((e) => localIdsFor('exam', t.id).includes(e.id));
        if (exam) void sessionRepo.create({ subjectId: exam.subjectId, mode: 'exam', questionIds: exam.questionIds }).then((s) => navigate(`/practice/${s.id}`));
        else navigate(`/open/exam/${encodeURIComponent(t.id)}`);
      } },
      { id: 'mixed', title: { es: 'Práctica mixta', en: 'Mixed practice' }, icon: 'play', keywords: 'todas asignaturas', when: none, run: () => navigate('/global-practice') },
      { id: 'new', title: { es: 'Nueva asignatura', en: 'New subject' }, icon: 'plus', when: none, run: newSubject },
      ...([['/', 'Hoy', 'Today'], ['/?in=questions', 'Buscar', 'Search'], ['/deliverables', 'Entregas', 'Deliverables'], ['/sessions', 'Sesiones', 'Sessions'], ['/stats', 'Estadísticas', 'Statistics'],
        ['/math', 'Calculadoras', 'Calculators'], ['/pdf-tools', 'Herramientas PDF', 'PDF tools'], ['/settings', 'Ajustes', 'Settings']] as const)
        .map(([to, es, en]) => ({ id: `go${to}`, title: { es, en }, icon: 'open', when: none, run: () => navigate(to) })),
      ...subjects.map((s) => ({ id: `subject-${s.id}`, title: { es: s.name, en: s.name }, icon: 'open', keywords: 'asignatura subject', when: none, run: () => navigate(`/subject/${s.id}`) })),
    ];
    const w = window as unknown as { hoardGestures?: Record<string, unknown> };
    w.hoardGestures = Object.assign(w.hoardGestures ?? {}, {
      actions, ctrlK: true,
      off: answering ? ['space', 'drag'] : [],
      open: (thing: Thing) => { if (thing.app !== 'hypatia') return false; navigate(`/open/${thing.kind}/${encodeURIComponent(thing.id)}`); return true; },
    });
  }, [subjects, pathname, answering]);
}
