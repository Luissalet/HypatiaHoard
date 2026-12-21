// Every colour, size and radius of the pages comes from the shared theme (src/hoard-theme.css). The names (ink, amber, sage,
// rose...) are the ones the pages were written with; here each one points at a role: a surface, a line, an ink or the accent.
const tok = (name) => `color-mix(in srgb, var(--hoard-${name}) calc(<alpha-value> * 100%), transparent)`;
const scale = (value, steps = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]) => Object.fromEntries(steps.map((s) => [s, value]));
const quiet = ['blue', 'purple', 'orange', 'emerald', 'yellow', 'violet', 'indigo', 'cyan', 'teal', 'green', 'red', 'pink', 'sky', 'fuchsia', 'lime'];

const ink = { 50: tok('tinta'), 100: tok('tinta'), 200: tok('tinta'), 300: tok('tinta-2'), 400: tok('tinta-2'), 500: tok('tinta-3'), 600: tok('tinta-3'), 700: tok('tinta-off'), 800: tok('tinta-off'), 900: tok('sobre-acento'), 950: tok('sobre-acento') };
const fill = { 50: tok('alza'), 100: tok('alza'), 200: tok('alza'), 300: tok('tinta-off'), 400: tok('tinta-off'), 500: tok('tinta-off'), 600: tok('elegido'), 700: tok('pasar'), 750: tok('pasar'), 800: tok('alza'), 850: tok('alza'), 900: tok('base'), 950: tok('base') };
const line = scale('var(--hoard-linea)');
const lineSoft = scale('var(--hoard-linea-suave)');

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      fontFamily: { display: ['var(--hoard-sans)'], body: ['var(--hoard-sans)'], mono: ['ui-monospace', 'Cascadia Mono', 'Consolas', 'monospace'], read: ['var(--hoard-serif)'] },
      fontSize: {
        xs: ['var(--hoard-f1)', '18px'], sm: ['var(--hoard-f2)', '20px'], base: ['var(--hoard-f2)', '20px'], lg: ['var(--hoard-f3)', '22px'],
        xl: ['var(--hoard-f4)', '26px'], '2xl': ['var(--hoard-f4)', '26px'], '3xl': ['var(--hoard-f4)', '26px'], '4xl': ['var(--hoard-f4)', '26px'], '5xl': ['var(--hoard-f4)', '26px'],
        dato: ['var(--hoard-f0)', '16px'], lectura: ['15.5px', '26px'],
      },
      borderRadius: { sm: 'var(--hoard-r1)', DEFAULT: 'var(--hoard-r1)', md: 'var(--hoard-r2)', lg: 'var(--hoard-r2)', xl: 'var(--hoard-r2)', '2xl': 'var(--hoard-r4)', '3xl': 'var(--hoard-r4)', full: 'var(--hoard-r1)' },
      boxShadow: { sm: 'none', DEFAULT: 'none', md: 'none', lg: 'var(--hoard-s2)', xl: 'var(--hoard-s3)', '2xl': 'var(--hoard-s3)' },
      colors: {
        ink: fill, hoja: tok('papel-2'), acento: tok('acento'),
        amber: { 50: tok('acento-alto'), 100: tok('acento-alto'), 200: tok('acento-alto'), 300: tok('acento-alto'), 400: tok('acento-alto'), 500: tok('acento'), 600: tok('acento-bajo'), 700: tok('acento-bajo'), 800: tok('acento-bajo'), 900: tok('acento-bajo') },
        sage: scale(tok('bien')), rose: scale(tok('peligro')),
        ...Object.fromEntries(quiet.map((name) => [name, scale(tok('tinta-off'))])),
      },
      textColor: {
        ink, amber: scale(tok('tinta')), sage: scale(tok('bien')), rose: scale(tok('peligro-tinta')),
        ...Object.fromEntries(quiet.map((name) => [name, scale(tok('tinta-2'))])),
        aviso: tok('acento-tinta'), papel: tok('papel-tinta'),
      },
      placeholderColor: { ink: scale(tok('tinta-3')) },
      borderColor: { DEFAULT: 'var(--hoard-linea-suave)', ink: { ...lineSoft, 500: 'var(--hoard-tinta-off)', 600: 'var(--hoard-tinta-off)' }, amber: line, sage: line, rose: scale(tok('peligro')), ...Object.fromEntries(quiet.map((name) => [name, line])) },
      divideColor: { ink: lineSoft },
      ringColor: { DEFAULT: 'var(--hoard-acento)', ink: line, amber: scale('var(--hoard-acento)'), rose: scale('var(--hoard-peligro)') },
      transitionDuration: { DEFAULT: '150ms', 200: '150ms', 300: '200ms', 500: '200ms', 700: '200ms' },
      transitionTimingFunction: { DEFAULT: 'var(--hoard-curva)' },
      animation: { 'fade-in': 'entra .15s var(--hoard-curva)', 'slide-up': 'entra .15s var(--hoard-curva)', 'pulse-soft': 'none', pulse: 'none', bounce: 'none', 'slide-in-right': 'entra .15s var(--hoard-curva)', 'slide-in-left': 'entra .15s var(--hoard-curva)' },
      keyframes: { entra: { '0%': { opacity: '0' }, '100%': { opacity: '1' } } },
    },
  },
  plugins: [],
};
