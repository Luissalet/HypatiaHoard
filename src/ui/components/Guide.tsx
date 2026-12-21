import { Modal } from '@/ui/components';

const PARTS: [string, [string, string][]][] = [
  ['Dentro de una asignatura', [
    ['Temas', 'Agrupan las preguntas. Arrastra un PDF sobre un tema para tenerlo a mano al practicar, leerlo o escucharlo. El tirador cambia el orden.'],
    ['Preguntas', 'Busca y filtra por tema, tipo, origen o autor. Elige varias para moverlas, etiquetarlas o sacarlas en PDF, pack o Anki. Una pregunta puede estar en varios temas.'],
    ['Practicar', 'Al azar, todas, las falladas, por tema, repaso inteligente o examen con reloj. Una sesión sin terminar se retoma desde Hoy.'],
    ['Plan', 'Reparte repasos, tarjetas nuevas y simulacros hasta la fecha del examen.'],
    ['Exámenes', 'Conjuntos de preguntas elegidas a mano, cada uno con sus resultados.'],
    ['Recursos', 'Los archivos de la asignatura: resúmenes, exámenes y práctica.'],
    ['Conceptos clave', 'Fórmulas, definiciones y observaciones, también a mano durante una sesión.'],
    ['IA', 'Saca preguntas de un PDF con el modelo que elijas en Ajustes.'],
  ]],
  ['Tipos de pregunta', [
    ['Test', 'Una o varias opciones correctas. Se corrige sola.'],
    ['Completar', 'Huecos escritos como {{respuesta}}. No distingue tildes ni mayúsculas.'],
    ['Desarrollo', 'Texto libre. Tú decides si está bien.'],
    ['Práctico', 'Texto libre y, si quieres, un resultado numérico.'],
  ]],
  ['Escribir', [
    ['Formato', 'Markdown: negrita, listas, tablas y código.'],
    ['Fórmulas', '$E = mc^2$ en la línea, $$\\int_a^b f(x)\\,dx$$ aparte.'],
  ]],
  ['Copias', [
    ['Copia personal', 'En Ajustes, guarda y recupera preguntas, estadísticas y ajustes en un archivo.'],
    ['Recursos', 'En Ajustes, importa un ZIP con los PDF ordenados por asignatura.'],
  ]],
];

export function Guide({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Modal open={open} onClose={onClose} title="Guía de uso" size="lg">
      {PARTS.map(([title, rows]) => (
        <section key={title} className="mb-4">
          <h3 className="mb-1 font-semibold">{title}</h3>
          <dl>{rows.map(([name, text]) => <div key={name} className="grid grid-cols-[128px_1fr] gap-2 border-t border-ink-700 py-1.5"><dt className="text-ink-300">{name}</dt><dd>{text}</dd></div>)}</dl>
        </section>
      ))}
    </Modal>
  );
}
