import { Icon } from './Icon';
import React, { useEffect, useId, useState } from 'react';
import { familyLanguage, useFamilyArrival } from './FamilyAddress';

// ─── Button ───────────────────────────────────────────────────────────────────

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  loading?: boolean;
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  className = '',
  children,
  disabled,
  ...props
}: ButtonProps) {
  const base = `h-btn${size === 'sm' ? ' h-btn-s' : ''}`;
  const variants = { primary: 'h-btn-1', secondary: '', ghost: 'h-btn-0', danger: 'h-btn-x' };

  return (
    <button
      className={`${base} ${variants[variant]} ${className}`}
      disabled={disabled || loading}
      {...props}
    >
      {loading && (
        <svg className="animate-spin h-3.5 w-3.5" viewBox="0 0 24 24" fill="none">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
        </svg>
      )}
      {children}
    </button>
  );
}

// ─── Input ────────────────────────────────────────────────────────────────────

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  hint?: string;
}

export function Input({ label, error, hint, className = '', id, ...props }: InputProps) {
  const inputId = id ?? label?.toLowerCase().replace(/\s+/g, '-');
  return (
    <div className="flex flex-col gap-1">
      {label && (
        <label htmlFor={inputId} className="text-xs text-ink-500">
          {label}
        </label>
      )}
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        className={`h-campo ${className}`}
        {...props}
      />
      {hint && !error && <p className="text-xs text-ink-500">{hint}</p>}
      {error && <p className="text-xs text-rose-400">{error}</p>}
    </div>
  );
}

// ─── Textarea ─────────────────────────────────────────────────────────────────

interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
  hint?: string;
}

export function Textarea({ label, error, hint, className = '', id, ...props }: TextareaProps) {
  const inputId = id ?? label?.toLowerCase().replace(/\s+/g, '-');
  return (
    <div className="flex flex-col gap-1">
      {label && (
        <label htmlFor={inputId} className="text-xs text-ink-500">
          {label}
        </label>
      )}
      <textarea
        id={inputId}
        aria-invalid={error ? true : undefined}
        className={`h-campo ${className}`}
        {...props}
      />
      {hint && !error && <p className="text-xs text-ink-500">{hint}</p>}
      {error && <p className="text-xs text-rose-400">{error}</p>}
    </div>
  );
}

// ─── Select ───────────────────────────────────────────────────────────────────

interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  error?: string;
}

export function Select({ label, error, className = '', id, children, ...props }: SelectProps) {
  const inputId = id ?? label?.toLowerCase().replace(/\s+/g, '-');
  return (
    <div className="flex flex-col gap-1">
      {label && (
        <label htmlFor={inputId} className="text-xs text-ink-500">
          {label}
        </label>
      )}
      <select
        id={inputId}
        aria-invalid={error ? true : undefined}
        className={`h-sel ${className}`}
        {...props}
      >
        {children}
      </select>
      {error && <p className="text-xs text-rose-400">{error}</p>}
    </div>
  );
}

// ─── Badge ────────────────────────────────────────────────────────────────────

interface BadgeProps {
  children: React.ReactNode;
  color?: 'amber' | 'sage' | 'rose' | 'ink' | 'blue';
}

export function Badge({ children, color = 'ink' }: BadgeProps) {
  const colors = { amber: 'h-ins-on', sage: 'h-ins-ok', rose: 'h-ins-x', ink: '', blue: '' };
  return (
    <span className={`h-ins ${colors[color]}`}>
      {children}
    </span>
  );
}

// ─── Card ─────────────────────────────────────────────────────────────────────

interface CardProps {
  children: React.ReactNode;
  className?: string;
  onClick?: () => void;
  hover?: boolean;
  'data-proposal-path'?: string;
}

export function Card({ children, className = '', onClick, hover = false, ...rest }: CardProps) {
  return (
    <div
      {...rest}
      className={`bloque ${hover ? 'bloque-pasa' : ''} ${className}`}
      onClick={onClick}
    >
      {children}
    </div>
  );
}

// ─── Modal ────────────────────────────────────────────────────────────────────

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  arrivalTitle?: string;
  children: React.ReactNode;
  size?: 'sm' | 'md' | 'lg' | 'xl';
}

export function Modal({ open, onClose, title, arrivalTitle, children, size = 'md' }: ModalProps) {
  const titleId = useId();
  const [dialog, setDialog] = useState<HTMLDivElement | null>(null);
  const announcement = useFamilyArrival(arrivalTitle ? dialog : null, arrivalTitle || '');
  useEffect(() => {
    if (!dialog || !arrivalTitle) return;
    const previous = document.activeElement;
    return () => { if (previous instanceof HTMLElement) previous.focus({ preventScroll: true }); };
  }, [dialog, arrivalTitle]);

  if (!open) return null;

  const sizes = {
    sm: 'max-w-sm',
    md: 'max-w-lg',
    lg: 'max-w-2xl',
    xl: 'max-w-4xl',
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="h-velo" onClick={onClose} />
      <div ref={arrivalTitle ? setDialog : undefined} role="dialog" aria-modal="true" tabIndex={-1}
        aria-labelledby={title ? titleId : undefined}
        onKeyDown={(event) => {
          if (!arrivalTitle) return;
          if (event.key === 'Escape') {
            event.stopPropagation();
            onClose();
          }
          if (event.key === 'Tab') {
            const focusable = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
              'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), a[href], [tabindex="0"]',
            )).filter((el) => el.getClientRects().length > 0);
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog) && last) {
              event.preventDefault();
              last.focus();
            } else if (!event.shiftKey && document.activeElement === last && first) {
              event.preventDefault();
              first.focus();
            }
          }
        }}
        className={`h-suelto relative z-10 w-full ${sizes[size]} max-h-[90vh] flex flex-col animate-slide-up`}>
        {title && (
          <div className="flex items-center justify-between px-4 h-11 flex-none">
            <h2 id={titleId} className="text-lg font-semibold truncate min-w-0">{title}</h2>
            <button
              aria-label={familyLanguage() === 'en' ? 'Close' : 'Cerrar'}
              onClick={onClose}
              className="h-btn h-btn-0 h-btn-i"
            >
              <Icon n="x" />
            </button>
          </div>
        )}
        {arrivalTitle && <span className="sr-only" role="status">{announcement}</span>}
        <div className="overflow-y-auto flex-1 px-4 pb-4 pt-1">{children}</div>
      </div>
    </div>
  );
}

// ─── Progress bar ─────────────────────────────────────────────────────────────

interface ProgressProps {
  value: number;
  max: number;
  color?: 'amber' | 'sage' | 'rose';
  className?: string;
}

export function Progress({ value, max, color = 'amber', className = '' }: ProgressProps) {
  const pct = max === 0 ? 0 : Math.round((value / max) * 100);
  return (
    <div role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} data-tone={color}
      className={`h-prog h-neutro ${className}`} style={{ '--v': pct / 100 } as React.CSSProperties} />
  );
}

// ─── Empty state ──────────────────────────────────────────────────────────────

interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}

export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="h-vacio">
      <b>{title}</b>
      {description && <span className="text-ink-300">{description}</span>}
      {action}
    </div>
  );
}

// ─── Question type badge ───────────────────────────────────────────────────────

export const TYPE_LABEL = { TEST: 'Test', DESARROLLO: 'Desarrollo', COMPLETAR: 'Completar', PRACTICO: 'Práctico' };

interface TypeBadgeProps {
  type: 'TEST' | 'DESARROLLO' | 'COMPLETAR' | 'PRACTICO';
}

export function TypeBadge({ type }: TypeBadgeProps) {
  return <Badge>{TYPE_LABEL[type]}</Badge>;
}

// ─── Difficulty stars ──────────────────────────────────────────────────────────

interface DifficultyProps {
  level?: number;
}

export function Difficulty({ level }: DifficultyProps) {
  if (!level) return null;
  return (
    <span className="nivel" title={`Dificultad ${level} de 5`} aria-label={`Dificultad ${level} de 5`}>
      {[1, 2, 3, 4, 5].map((i) => <i key={i} data-on={i <= level || undefined} />)}
    </span>
  );
}

// ─── Tabs ─────────────────────────────────────────────────────────────────────

interface Tab {
  id: string;
  label: string;
  icon?: React.ReactNode;
}

interface TabsProps {
  tabs: Tab[];
  active: string;
  onChange: (id: string) => void;
}

export function Tabs({ tabs, active, onChange }: TabsProps) {
  return (
    <div className="h-tabs pestanas" role="tablist">
      {tabs.map((tab) => (
        <button key={tab.id} type="button" role="tab" aria-selected={active === tab.id} onClick={() => onChange(tab.id)}>
          {tab.icon}{tab.label}
        </button>
      ))}
    </div>
  );
}

// ─── Countdown ────────────────────────────────────────────────────────────────

interface CountdownProps {
  examDate?: string;
}

export function Countdown({ examDate }: CountdownProps) {
  if (!examDate) return null;
  const exam = new Date(examDate);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const diff = Math.ceil((exam.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));

  if (diff < 0) return <span className="text-ink-500">Pasado</span>;
  if (diff === 0) return <span className="text-rose-400">Hoy</span>;
  return <span className={diff <= 7 ? 'text-rose-400' : 'text-ink-300'}>{diff === 1 ? 'mañana' : `${diff} días`}</span>;
}

// ─── Stats summary ─────────────────────────────────────────────────────────────

interface StatsProps {
  seen: number;
  correct: number;
  wrong: number;
}

export function StatsSummary({ seen, correct, wrong }: StatsProps) {
  const pct = seen === 0 ? 0 : Math.round((correct / seen) * 100);
  return (
    <span className="text-xs text-ink-500">
      {seen === 0 ? 'Sin ver' : `${seen} ${seen === 1 ? 'vez' : 'veces'}, ${correct} bien, ${wrong} mal (${pct} %)`}
    </span>
  );
}
