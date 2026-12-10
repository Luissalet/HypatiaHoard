/**
 * renderMd.ts
 *
 * Utilidad compartida para renderizar Markdown con soporte KaTeX.
 *
 * Soporta los delimitadores más habituales:
 *   - $...$ y $$...$$ (estilo pandoc/KaTeX)
 *   - \(...\) y \[...\]  (estilo LaTeX)
 *
 * Preprocesa el texto para:
 *   1. Normalizar \(...\)/\[...\] → $...$/$$..$$ (marked-katex-extension format)
 *   2. Colapsar saltos de línea dentro de $$...$$ (marked los rompería como párrafos)
 */

import { Marked } from 'marked';
import markedKatex from 'marked-katex-extension';
import 'katex/dist/katex.min.css';

function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function safeMarkdownUrl(href: string, image = false): boolean {
  // Marked preserves entities in URLs. A browser decodes them as HTML before navigating.
  if (/&(?:#|colon;|tab;|newline;)/i.test(href)) return false;
  try {
    const url = new URL(href, 'https://markdown.invalid');
    if (url.protocol === 'http:' || url.protocol === 'https:') return true;
    return !image && (url.protocol === 'mailto:' || url.protocol === 'hoard:');
  } catch {
    return false;
  }
}

const markdown = new Marked(markedKatex({ throwOnError: false, nonStandard: true }), {
  renderer: {
    html: ({ text }) => escapeHtml(text),
    link({ href, tokens }) {
      return safeMarkdownUrl(href) ? false : this.parser.parseInline(tokens);
    },
    image({ href, text }) {
      return safeMarkdownUrl(href, true) ? false : escapeHtml(text);
    },
  },
});

/**
 * Convierte delimitadores \(...\) y \[...\] a los equivalentes
 * $...$ y $$...$$ que entiende marked-katex-extension.
 */
function normalizeLatexDelimiters(text: string): string {
  return text
    // \[...\]  →  $$\n...\n$$   (display math)
    .replace(/\\\[([\s\S]+?)\\\]/g, (_m, math) => `$$\n${math}\n$$`)
    // \(...\)  →  $...$           (inline math)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_m, math) => `$${math}$`);
}

/**
 * Colapsa saltos de línea dentro de bloques $$...$$ a espacios.
 *
 * marked-katex-extension no soporta display math multilínea: si el contenido
 * entre $$ tiene \n, marked lo trata como párrafos Markdown normales y KaTeX
 * nunca lo procesa. Esta función convierte esos \n en espacios para que el
 * bloque se mantenga íntegro.
 *
 * Esto es especialmente importante para matrices, aligned, cases, etc. que
 * los LLMs suelen generar con saltos de línea reales.
 */
function collapseDisplayMathNewlines(text: string): string {
  return text.replace(/\$\$([\s\S]+?)\$\$/g, (_m, math) => {
    return '$$' + math.replace(/\n/g, ' ') + '$$';
  });
}

/** Renderiza texto Markdown (con LaTeX) a HTML. */
export function renderMd(text: string): string {
  if (!text) return '';
  try {
    let processed = normalizeLatexDelimiters(text);
    processed = collapseDisplayMathNewlines(processed);
    return markdown.parse(processed, { async: false });
  } catch {
    return escapeHtml(text);
  }
}