import { useEffect, useRef, useState, type ReactNode } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useStore } from '@/ui/store';
import { useRole, setRole } from '@/data/role';
import { useHoardMode } from '@/data/hoardMode';
import { useTheme } from '@/ui/context/ThemeContext';
import { commitAndCleanContributions, removeDuplicateQuestions } from '@/data/exportImport';
import { Icon } from '@/ui/components/Icon';
import { MenuButton, type MenuItem } from '@/ui/components/Menu';
import { Guide } from '@/ui/components/Guide';
import { SyncState } from '@/ui/components/HoardChip';
import { NewSubject } from './NewSubject';
import { useAppData } from './appData';
import { useGestures } from './useGestures';
import { hoardThing } from '@/ui/components/FamilyAddress';

const TEACHER = [['clases', 'Clases'], ['examenes', 'Exámenes'], ['rubricas', 'Rúbricas'], ['entregas', 'Corrección'], ['analisis', 'Análisis']];
/** Screens where the person is answering, reading or listening: the side list steps aside. */
const FOCUS = /^\/(practice|flashcard|oral|results)\b|\/(read|listen|listen-resource)\b/;
const paypal = import.meta.env.VITE_DONATION_PAYPAL_URL?.trim();
const coffee = import.meta.env.VITE_DONATION_COFFEE_URL?.trim();

export function Shell({ children }: { children: ReactNode }) {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const hoard = useHoardMode();
  const role = useRole();
  const { theme, toggleTheme } = useTheme();
  const subjects = useStore((s) => s.subjects);
  const loadSubjects = useStore((s) => s.loadSubjects);
  const rev = useStore((s) => s.hoardStatus?.rev);
  const { numbers, refresh } = useAppData();
  const [side, setSide] = useState(false);
  const [creating, setCreating] = useState(false);
  const [guide, setGuide] = useState(false);
  const [toast, setToast] = useState('');
  const [install, setInstall] = useState<Event | null>(null);
  const page = useRef<HTMLElement>(null);
  useGestures({ answering: FOCUS.test(pathname), newSubject: () => setCreating(true) });

  useEffect(() => { if (!subjects.length) void loadSubjects(); }, []);
  useEffect(() => { void refresh(); }, [subjects, rev, pathname]);
  useEffect(() => { setSide(false); page.current?.scrollTo({ top: 0 }); }, [pathname]);
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(''), 5000); return () => clearTimeout(t); }, [toast]);
  useEffect(() => {
    const keep = (e: Event) => { e.preventDefault(); setInstall(e); };
    addEventListener('beforeinstallprompt', keep);
    return () => removeEventListener('beforeinstallprompt', keep);
  }, []);

  const duplicates = async () => {
    if (!confirm('¿Eliminar las preguntas duplicadas?\n\nDe cada grupo igual se conserva la que tiene más historial. No se puede deshacer.')) return;
    try {
      const { removed, checked } = await removeDuplicateQuestions();
      setToast(removed ? `${removed} duplicadas eliminadas de ${checked}` : `Ninguna duplicada en ${checked} preguntas`);
      await loadSubjects();
    } catch (error) { setToast(String(error)); }
  };
  const integrate = async () => {
    if (!confirm('¿Integrar las contribuciones en el banco global?\n\nSe actualiza src/data/global-bank.json. Tus preguntas y estadísticas no cambian.')) return;
    try {
      const r = await commitAndCleanContributions();
      setToast(r.wroteToFile ? `Banco actualizado: ${r.questionsInBank} preguntas y ${r.conceptsInBank} conceptos` : 'No se ha podido escribir el archivo: solo funciona en desarrollo');
      await loadSubjects();
    } catch (error) { setToast(String(error)); }
  };
  const more = (): MenuItem[] => [
    { label: 'Guía de uso', onSelect: () => setGuide(true) },
    { label: 'Eliminar duplicadas', onSelect: () => void duplicates() },
    ...(!hoard ? [{ label: 'Integrar contribuciones en el banco', onSelect: () => void integrate() }] : []),
    { label: 'Recargar la app', onSelect: () => window.location.reload() },
    { label: 'Instalar en este equipo', onSelect: () => { if (install) void (install as unknown as { prompt: () => Promise<void> }).prompt(); else setToast('Usa «Instalar» o «Añadir a inicio» en el menú del navegador'); } },
    ...(paypal || coffee ? [{ label: '', separator: true }] : []),
    ...(paypal ? [{ label: 'Donar por PayPal', href: paypal }] : []),
    ...(coffee ? [{ label: 'Donar por Buy Me a Coffee', href: coffee }] : []),
  ];

  const due = subjects.reduce((n, s) => n + (numbers[s.id]?.due ?? 0), 0);
  const total = subjects.reduce((n, s) => n + (numbers[s.id]?.total ?? 0), 0);
  const searching = pathname === '/' && /[?&](q|in)=/.test(search);
  const item = (to: string, label: string, count?: ReactNode, on = pathname === to) => (
    <NavLink key={to} to={to} className="h-fila" aria-current={on ? 'true' : undefined} onClick={() => setSide(false)}><span className="h-crece">{label}</span>{count ? <small>{count}</small> : null}</NavLink>
  );

  return (
    <div className="h-app" data-sin={`inspector${FOCUS.test(pathname) ? ' lateral' : ''}`} data-ve={side ? 'lateral' : undefined}>
      <header className="h-barra">
        <button type="button" className="h-btn h-btn-0 h-btn-i solo-movil" aria-label="Menú" aria-expanded={side} onClick={() => setSide(!side)}><Icon n={side ? 'x' : 'menu'} /></button>
        <button type="button" className="marca" onClick={() => navigate('/')}><i className="h-canal" /><b>Hypatia</b></button>
        <button type="button" className="buscador" onClick={() => navigate('/?in=questions')} aria-label="Buscar"><Icon n="search" /><span>Buscar preguntas, pasajes, informes</span></button>
        <span className="h-crece" />
        <span id="faustus-slot" />
        <button type="button" className="h-btn h-btn-0 h-btn-i" onClick={toggleTheme} aria-label={theme === 'dark' ? 'Tema claro' : 'Tema oscuro'} title={theme === 'dark' ? 'Tema claro' : 'Tema oscuro'}><Icon n="light" /></button>
        <MenuButton label="Más" items={more} />
      </header>

      <nav className="h-lateral h-panel" aria-label="Hypatia">
        {item('/', 'Hoy', due, pathname === '/' && !searching)}
        {item('/?in=questions', 'Buscar', undefined, searching)}
        {item('/deliverables', 'Entregas')}
        {item('/sessions', 'Sesiones')}
        {item('/stats', 'Estadísticas')}
        {hoard && item('/math', 'Calculadoras')}
        {item('/pdf-tools', 'Herramientas PDF')}
        <div className="grupo"><span>Asignaturas</span>
          <button type="button" className="h-btn h-btn-0 h-btn-s h-btn-i" aria-label="Nueva asignatura" title="Nueva asignatura" onClick={() => setCreating(true)}><Icon n="plus" size={14} /></button></div>
        {subjects.map((s) => (
          <NavLink key={s.id} to={`/subject/${s.id}`} className="h-fila" aria-current={pathname.startsWith(`/subject/${s.id}`) || pathname.endsWith(`/${s.id}`) ? 'true' : undefined} title={s.name} data-hoard-drop={hoardThing('subject', s.id, s.name)['data-hoard-thing']}>
            <i className="h-canal" data-look="data" style={{ background: s.color }} /><span className="h-crece">{s.name}</span>{numbers[s.id]?.due ? <small>{numbers[s.id].due}</small> : null}
          </NavLink>
        ))}
        {role === 'teacher' && (
          <>
            <div className="grupo"><span>Profesor</span></div>
            {TEACHER.map(([tab, label]) => item(`/teacher?tab=${tab}`, label, undefined, pathname === '/teacher' && (new URLSearchParams(search).get('tab') ?? 'clases') === tab))}
          </>
        )}
        <div className="abajo">
          {item('/marketplace', 'Marketplace')}
          {item('/settings', 'Ajustes')}
          <div className="h-seg" role="group" aria-label="Rol">
            <button type="button" aria-pressed={role === 'student'} onClick={() => setRole('student')}>Estudiante</button>
            <button type="button" aria-pressed={role === 'teacher'} onClick={() => setRole('teacher')}>Profesor</button>
          </div>
        </div>
      </nav>

      <main ref={page} className="h-centro pagina">{children}</main>

      <footer className="h-estado h-barra">
        <span>{subjects.length} {subjects.length === 1 ? 'asignatura' : 'asignaturas'}, {total} {total === 1 ? 'pregunta' : 'preguntas'}</span>
        <span>{due ? `${due} para hoy` : 'Nada para hoy'}</span>
        <span className="h-crece" />
        {hoard && <SyncState />}
      </footer>

      <NewSubject open={creating} onClose={() => setCreating(false)} />
      <Guide open={guide} onClose={() => setGuide(false)} />
      {toast && <div className="aviso-flotante"><div className="h-toast h-suelto" role="status">{toast}<button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => setToast('')}>Cerrar</button></div></div>}
    </div>
  );
}
