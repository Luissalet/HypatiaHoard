/** The line icons of the app: 16 px, the colour of the text around them. */
const PATHS: Record<string, string> = {
  x: 'M4 4l8 8M12 4l-8 8',
  pencil: 'M10.6 3.2l2.2 2.2L5.6 12.6l-2.8.6.6-2.8zM9.2 4.6l2.2 2.2',
  copy: 'M5.5 5.5h7v7h-7zM3.5 10.5v-7h7',
  grip: 'M6 4v0M10 4v0M6 8v0M10 8v0M6 12v0M10 12v0',
  book: 'M8 4.2C6.6 3.2 4.6 3 2.8 3.4v8.8c1.8-.4 3.8-.2 5.2.8 1.4-1 3.4-1.2 5.2-.8V3.4C11.4 3 9.4 3.2 8 4.2zM8 4.2V13',
  eye: 'M1.8 8S4 3.8 8 3.8 14.2 8 14.2 8 12 12.2 8 12.2 1.8 8 1.8 8zM8 10a2 2 0 100-4 2 2 0 000 4z',
  headphones: 'M2.8 10V8a5.2 5.2 0 0110.4 0v2M2.8 9.2h2v3.6h-1a1 1 0 01-1-1zM13.2 9.2h-2v3.6h1a1 1 0 001-1z',
  clip: 'M11.8 7.2l-4.4 4.4a2.5 2.5 0 01-3.5-3.5L8.6 3.4a1.7 1.7 0 012.4 2.4l-4.6 4.6a.8.8 0 01-1.2-1.2l4-4',
  note: 'M3.5 2.8h9v7.4l-3 3h-6zM9.5 13.2v-3h3M5.5 5.8h5M5.5 8h3',
  star: 'M8 2.4l1.7 3.6 3.9.5-2.9 2.7.8 3.9L8 11.2l-3.5 1.9.8-3.9L2.4 6.5l3.9-.5z',
  plus: 'M8 3.2v9.6M3.2 8h9.6',
  search: 'M7 11.4a4.4 4.4 0 100-8.8 4.4 4.4 0 000 8.8zM10.2 10.2l3.4 3.4',
  menu: 'M2.6 4.4h10.8M2.6 8h10.8M2.6 11.6h10.8',
  more: 'M3.6 8v0M8 8v0M12.4 8v0',
  back: 'M9.8 3.4L5.2 8l4.6 4.6',
  next: 'M6.2 3.4L10.8 8l-4.6 4.6',
  down: 'M3.4 6.2L8 10.8l4.6-4.6',
  play: 'M5 3.4v9.2l7.4-4.6z',
  pause: 'M5.4 3.6v8.8M10.6 3.6v8.8',
  mic: 'M8 9.8a2 2 0 002-2V4.4a2 2 0 10-4 0v3.4a2 2 0 002 2zM3.8 7.6a4.2 4.2 0 008.4 0M8 11.8v2',
  link: 'M6.6 9.4l2.8-2.8M7.4 4.8l1.4-1.4a2.6 2.6 0 013.8 3.8l-1.4 1.4M8.6 11.2l-1.4 1.4a2.6 2.6 0 01-3.8-3.8l1.4-1.4',
  file: 'M4 2.4h5l3 3v8.2H4zM9 2.4v3h3',
  folder: 'M2.4 4.2h3.8l1.4 1.6h6v6.8H2.4z',
  image: 'M2.6 3.4h10.8v9.2H2.6zM2.6 10.4l3-3 2.6 2.6 1.8-1.8 3.4 3.4',
  trash: 'M3.4 4.6h9.2M6.4 4.4V3h3.2v1.4M4.6 4.8l.6 8.2h5.6l.6-8.2',
  sync: 'M12.8 6.4A5 5 0 003.6 5.6M3.2 9.6a5 5 0 009.2.8M3.4 2.8v2.8h2.8M12.6 13.2v-2.8H9.8',
  light: 'M8 13.2A5.2 5.2 0 108 2.8a5.2 5.2 0 000 10.4zM8 2.8v10.4',
  check: 'M3.2 8.4l3.2 3.2 6.4-7',
  out: 'M9 3h4v4M13 3L7.6 8.4M11.4 9.4v3.2H3.4V4.6h3.2',
  cal: 'M2.8 4h10.4v9.2H2.8zM2.8 6.8h10.4M5.4 2.6V5M10.6 2.6V5',
};

export function Icon({ n, size = 16, fill = false, className = '' }: { n: string; size?: number; fill?: boolean; className?: string }) {
  const dots = n === 'more' || n === 'grip';
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 16 16" fill={fill ? 'currentColor' : 'none'} stroke="currentColor"
      strokeWidth={dots ? 2 : 1.3} strokeLinecap="round" strokeLinejoin="round" className={`flex-none ${className}`}>
      <path d={PATHS[n] ?? PATHS.file} />
    </svg>
  );
}
