<img src="app-icon.png" width="96" alt="">

# Hypatia's Hoard

Aplicación de estudio local con repaso espaciado, un cuaderno sobre tus propias fuentes, matemáticas exactas y un rol de profesor, controlable por un asistente mediante MCP. Es la segunda versión de Exam Coach. [English](README.md)

## Qué es

Hypatia's Hoard ejecuta la aplicación de estudio Exam Coach como PWA con un servidor local en Python (`hypatia/`) en `http://127.0.0.1:5187` por defecto. El servidor guarda los datos de estudio en SQLite y los sincroniza con el IndexedDB de la app. Añade control por asistente vía MCP, un rol de profesor, un cuaderno sobre tus fuentes y un motor de matemáticas exactas. La interfaz de estudio está principalmente en castellano.

El servidor usa los modelos configurados a través de Hoard Link (incluido en `hypatia/hoard_link/`) y avisa cuando falta un modelo necesario. La extracción de preguntas en el navegador también admite proveedores configurados por separado. Prospero's Hoard pone las voces del pódcast, Borges's Hoard proporciona los embeddings del cuaderno y Kafka's Hoard lee los PDF escaneados para el cuaderno. La búsqueda del cuaderno puede usar coincidencias de texto cuando no hay embeddings.

Instala paquetes de asignaturas desde el Marketplace o desde un archivo. Los registros de estudio locales y los recursos extraídos de las asignaturas usan `data/` y `resources/` por defecto. Git ignora esas carpetas y los paquetes `.examcoach.enc` y `.examcoach.zip`.

## Qué hace

### Estudio
- Asignaturas, temas y cuatro tipos de pregunta (test, desarrollo, completar, práctico) con Markdown y LaTeX.
- Sesiones de práctica: aleatoria, todas las preguntas, falladas, por tema, repaso espaciado inteligente y exámenes cronometrados. Tarjetas y práctica mixta entre asignaturas.
- Repaso espaciado con SM-2 o FSRS-5 (retención deseada del 70 al 97 %); las tarjetas conservan su historial SM-2 y el asistente califica con el mismo planificador.
- Hoy: lo que toca repasar, las sesiones sin terminar, los próximos días con sus exámenes y entregas y todas las asignaturas con su avance, en una pantalla.
- Preguntas al día con su original: las tarjetas hechas con una tabla de otra app y las lecciones hechas con un documento recuerdan de dónde salen. Si el original cambia, cada pregunta afectada recibe su corrección para conservarla o descartarla, las filas o pasajes nuevos llegan como preguntas nuevas y el historial de repaso se mantiene. No necesita modelo.
- Estadísticas, temas débiles, conceptos clave, actividades y entregas.
- En **Cuaderno → Lecciones**, elige una fuente indexada para leer un resumen con frases del original y completar hasta dos huecos por página o fragmento. Usa **Vista previa** para revisar el material antes de guardarlo. Las preguntas entran en el repaso espaciado. Tras responder puedes abrir el pasaje verificado o practicar otro ejemplo si lo hay.
- Las lecciones guiadas dividen un documento en secciones y crean una pregunta por concepto clave, con lectura por secciones y seguimiento del dominio. En el cuaderno puedes pegar texto o subir un PDF con texto seleccionable, texto plano o Markdown. `lesson_from_document` también acepta rutas a archivos locales como DOCX y EPUB. Las lecciones pueden extraer los conceptos mediante reglas cuando el modelo no está disponible.
- Tarjetas de página: lecciones HTML saneadas que se califican como cualquier tarjeta.
- Calendario de estudio: filtra las entregas y los exámenes por fechas, asignatura y estado, y previsualiza y descarga la selección como archivo iCalendar (`.ics`).
- Lee o escucha el PDF de un tema desde la asignatura. Las herramientas PDF permiten unir, dividir, extraer o rotar páginas, convertir imágenes en PDF, añadir una marca de agua y editar metadatos.

### Repaso oral
- Activa **Revisar la transcripción y confirmar la nota** al empezar. Pulsa **Corregir transcripción**, cambia lo que se entendió mal y pulsa **Volver a evaluar**. Solo se programa un repaso al elegir nota. Se señalan los fragmentos repetidos y se muestran únicamente citas del evaluador presentes en la respuesta.
- Las tarjetas pendientes se leen en voz alta. Responde con el micrófono, con un archivo de audio o por escrito. Cuando hay modelo de lenguaje, califica por significado y admite paráfrasis y sinónimos.
- La corrección se dice en voz alta, la nota se registra en el calendario de repaso y sigue la siguiente tarjeta sola. Funciona sin ratón con teclado y órdenes de voz (repetir, siguiente, parar, «no lo sé»).
- Sin modelo de lenguaje, las tarjetas de test y completar se califican por reglas y las abiertas te piden la nota.

### Ensayo de objeciones
- Una presentación de Cicero's Hoard se convierte en una asignatura con un tema por diapositiva y una pregunta difícil por objeción, cada una con la respuesta que la diapositiva debe sostener y la evidencia literal de sus fuentes. Las objeciones se pueden escribir a mano o dejar que el modelo de lenguaje las redacte a partir de las diapositivas y sus fuentes.
- El texto y las notas de cada diapositiva se comprueban contra sus objeciones; las que no aguantan vuelven a Cicero como defectos y, al comprobar de nuevo tras corregirlas, se cierran allí. Si cambia una fuente que cita una diapositiva (una revisión nueva del informe o de sus datos), la siguiente comprobación reescribe las objeciones de esa diapositiva contra las fuentes tal como están y dice cuáles reescribió. Si en ese momento no responde el modelo, solo revisa sus citas y la objeción queda pendiente: no se juzga contra la respuesta antigua, su defecto sigue en Cicero como estaba y la siguiente comprobación la reescribe aunque la fuente no vuelva a cambiar. Deshacer la comprobación las devuelve como estaban. Las mismas preguntas se pueden ensayar en voz alta con el repaso oral.

### Plan de estudio
- Un plan día a día hasta el examen: repasos programados, tarjetas nuevas repartidas por temas, un simulacro cronometrado semanal y otro antes del examen, ponderados hacia los temas débiles, y un repaso final. Fija la fecha del examen, los minutos diarios, los días de descanso y el tamaño del simulacro; los días sobrecargados se marcan. No interviene ningún modelo.

Selecciona preguntas en el buscador del inicio para practicar con una o varias asignaturas. Usa **Ver selección** para revisar o quitar preguntas de búsquedas anteriores. Guarda la selección en **Listas de práctica** para volver a usarla en una nueva sesión.

### Cuaderno sobre tus fuentes

En **Evidencias**, busca informes por título o asignatura. Con **Solo revisiones vigentes** verás el último informe de cada rama. Prepara un informe con una afirmación, preguntas pendientes y pasajes guardados con sus notas y enlaces. Al crear o revisar un informe, elige citas de otros informes y vuelve a la cita de origen desde la nueva ficha. Convierte una pregunta pendiente en una tarjeta con respuesta de referencia y enlace al informe. Practica juntas las tarjetas guardadas desde el informe. Copia la dirección de familia para volver directamente a la ficha. Cada pasaje citado tiene su dirección para abrirlo dentro del informe. Usa **Buscar citas** junto a la afirmación para saltar a un pasaje por página, fragmento, título o nota. Desde la cita enfocada puedes abrir la anterior o la siguiente. Prepara una revisión enlazada cuando cambies la afirmación, las preguntas o los pasajes. Elige qué citas conservar y en qué orden. En la nueva revisión puedes editar o retirar sus notas. **Editar esta nota** abre el editor desde la cita enfocada y vuelve a ella al guardar. Desde el historial puedes abrir revisiones anteriores, posteriores y de otras ramas. Compara dos revisiones para ver qué cambió y saltar a una cita en la versión correspondiente. Con **Comprobar si las citas siguen vigentes** comparas cada pasaje con su fuente tal como está ahora. Si el archivo se ha editado, se vuelve a leer, y un pasaje corregido enseña su texto actual. Guarda una revisión enlazada con ese texto en un paso. Descarga una revisión anotada o la cita enfocada en Markdown con enlaces a las citas y a sus fuentes originales. Archiva una revisión con sus notas, citas y enlace de regreso. Abre material relacionado o añade un extracto a la asignatura del informe. Publícalo en la memoria central con las citas y revisiones de origen. Los pasajes recibidos aparecen con su página o fragmento y la revisión de origen. Una entrega dirigida a un informe existente crea una revisión enlazada. Desde **Abrir origen** puedes volver al punto indicado por la aplicación que la envió. Abre el formulario desde la afirmación con **Ir al envío** o desde un pasaje enfocado con **Enviar esta cita** para dejarlo seleccionado. Elige qué citas enviar a la familia como descubrimiento, hipótesis de expediente o borrador editable y abre el resultado desde el recibo. Los recibos nuevos muestran la afirmación y enlazan con cada pasaje enviado. Puedes recuperar un destino de esta revisión o de la inmediatamente anterior.

**Comprobación del resultado** separa en cada informe tres hechos: el manuscrito publicado (enunciado, versión y enlace), la formalización disponible (enlace, carpeta o fichero local, la declaración que enuncia el resultado y la cobertura declarada) y la comprobación local ejecutada aquí con Lean (pasa, falla o no ejecutada, huecos como `sorry`, axiomas añadidos, si la declaración está en los ficheros y versión de la herramienta). Un fichero formal por sí solo nunca cuenta como prueba. Una ejecución que compila solo se vincula al enunciado mediante la declaración indicada y queda desactualizada si cambian el enunciado, la versión, los enlaces, la cobertura, la declaración, la ruta o los ficheros, o si los ficheros ya no están. Una revisión nueva del informe parte de la ficha anterior y muestra la ejecución previa como desactualizada si cambió el enunciado.

Para comprobar un fichero `.lean` independiente de confianza, Hypatia busca primero Lean en el PATH. También admite una distribución oficial descomprimida en `tools/lean` dentro del directorio de datos, con el ejecutable en `tools/lean/bin`. Esta opción mantiene intacto el PATH y omite los proyectos con `lakefile.lean`, `lakefile.toml` o `lean-toolchain`. Los proyectos requieren las herramientas instaladas por el usuario. En `GET /api/health`, `proofCheckers` indica el origen de cada herramienta sin ejecutarla.

**Comprobar igualdad** compara por separado ambos lados del enunciado completo como identidad polinómica en x sobre los racionales. Por ejemplo, `(x+1/2)^2 = x^2+x+1/4`. El resultado incluye la diferencia exacta y pertenece a esa revisión. El historial también compara enunciados, versiones y enlaces.

En **Guardados**, archiva pasajes y sus notas en un documento de la familia con enlaces a los originales.

Usa **Ver relacionados** en un pasaje para abrir material de la familia o incorporar un extracto a la misma asignatura. En una cita, **Ver en el cuaderno** abre el pasaje indexado o su fuente.
- Elige **Pasajes** en el buscador del inicio para encontrar texto en toda la biblioteca indexada. Filtra por asignatura y abre directamente el fragmento encontrado.
- Crea una tarjeta de repaso desde un pasaje. La tarjeta conserva un enlace a la fuente y toma el texto del pasaje como respuesta si dejas el campo en blanco.
- Guarda un pasaje con una nota opcional y vuelve a él desde **Guardados**, en el buscador del inicio. Selecciona varios pasajes guardados para reunirlos en una fuente indexada con sus notas y citas.
- En **Familia**, en el buscador del inicio, busca material en la memoria central o pega una dirección de la familia para abrirla directamente. Abre el original o añade un extracto al cuaderno de una asignatura con su dirección de origen. Para un documento de Kafka también puedes incorporar las páginas de texto que facilita el archivo.
- Publica una guía de estudio o un glosario terminado en la memoria central, en el ámbito de su asignatura. La dirección publicada abre el material de estudio original. También puedes archivarlo en Kafka como documento con un enlace de regreso al original.
- Busca en fuentes PDF, Markdown, texto plano y DOCX. Pide respuestas con citas, genera guías de estudio, informes, preguntas frecuentes, glosarios, cronologías, un mapa mental o un resumen de audio a dos voces, y practica con un tutor socrático.
- Convierte una sección de preguntas frecuentes terminada en preguntas de práctica, un glosario en conceptos clave o una guía, un informe o una cronología en una página de repaso.
- Al practicar una pregunta recién convertida con una cita inequívoca, pulsa **Abrir pasaje** después de responder. Si en el banco hay otra pregunta del mismo pasaje o página, puedes añadirla al final de la sesión. Si se retiró la fuente o cambió el pasaje, verás por qué no se puede abrir. En modo examen se oculta esta ayuda.

Puedes elegir cómo se responde la búsqueda del cuaderno: `local` (por defecto, sin cambios), `shadow` o `mopple`. Con `shadow` la biblioteca local sigue respondiendo cada búsqueda y la misma pregunta se envía también en segundo plano a Mopple's Hoard (la memoria central de la familia) para comparar ambas respuestas. Cada comparación es una línea de `data/mopple-shadow.jsonl` (con tope) y el resumen está en `knowledgeBackend` de `/api/health`. Un Mopple lento o ausente nunca retrasa ni cambia una respuesta. Con `mopple` Mopple ordena y la biblioteca local responde: la pregunta va a Mopple con el ámbito de la asignatura, pidiendo pasajes si Mopple lo admite y documentos si no; de cada resultado se lee el id del fragmento en su localizador, el pasaje se carga de la base de datos local en el orden de Mopple, se descartan los fragmentos que ya no existen o que quedan fuera del tema o de las fuentes elegidas, y los huecos se completan con los mejores pasajes locales por palabras de los documentos que Mopple nombró. La respuesta tiene exactamente la forma local. Cuando Mopple responde, la búsqueda local completa (cuyo paso lento es calcular el embedding de la consulta) no se ejecuta; solo corre cuando hace falta su respuesta. Si Mopple falla, tarda más de 2,5 s, ya tiene 4 preguntas en curso o no encuentra nada cuando la búsqueda local sí, se sirve la respuesta local y se cuenta; `knowledgeBackend` en `/api/health` muestra además `servedByMopple`, `fallbacks`, `lastFallbackReason`, `lastMoppleMs` y `timeoutS`. Se cambia sin reiniciar con `PUT /api/settings/knowledge-backend` y el cuerpo `{"backend": "shadow"}` (token de `data/mcp-token`; `GET` en la misma ruta lo consulta) o con la tool de agente `knowledge_backend`; se guarda en la base de datos de la app y se aplica a la siguiente búsqueda. Si `HYPATIA_KNOWLEDGE_BACKEND` está definida, manda sobre el valor guardado. Un valor desconocido se rechaza con un error y no cambia nada. `knowledgeBackend.source` en `/api/health` indica de dónde sale el valor: `env`, `setting` o `default`.

Fila del registro en sombra (`data/mopple-shadow.jsonl`, un objeto JSON por línea): `at`, `query_sha` (los 12 primeros caracteres hexadecimales del SHA-256 de la pregunta recortada y en minúsculas) y `query_len` (nunca la pregunta), `subject`, `lane` (`subject`: toda la biblioteca; `topic`: acotada a un tema; `sources`: acotada a las fuentes elegidas), `k`, `local` (ids de fuente locales por orden), `localMs`, `moppleMs`, `error`, `mopple` (ids de fuente de Mopple dentro del ámbito), `mopplePassages` (`sourceId`, `ord`), `overlap` y `local_recall` (el mismo número: la parte de los ids locales que Mopple también lista; `null` si la respuesta local está vacía o la llamada falló), `missingInMopple`, `missingLocally`, `unmapped`, `outOfScope`. Todas las llamadas a Mopple pasan por el `recall` público del cliente común (pasajes con `granularity: "passage"`).

La búsqueda local calcula el embedding de cada consulta para reordenar los candidatos por palabras. Se prueban tres proveedores por orden: Mopple's Hoard (solo si su modelo es el de los vectores ya guardados; si no, se salta, porque los vectores de dos modelos no se pueden comparar), Borges's Hoard (el embedder de la familia) y el backend propio de Hoard Link de la app. Cuando el sentido no puede contar, la búsqueda va por palabras y lo dice: `words_only` (`wordsOnly` en `/api/notebook/search`) vale `other_model` si los vectores guardados son de otro modelo, `no_model` si nadie calcula ahora el vector de la consulta y `not_indexed` si las fuentes aún no tienen vectores; los dos primeros salen también en `note`. Los vectores de otro modelo se rehacen en segundo plano en cuanto una búsqueda los encuentra, y mientras tanto cuentan los que ya están hechos con el modelo en uso. La biblioteca mantiene un solo modelo: con el embedder de la familia parado, el backend propio solo calcula vectores si todos los guardados son suyos. Un proveedor que no está (app o hub caídos, nada resuelto, conexión rechazada, tiempo agotado) no se vuelve a consultar durante 60 s, así que la búsqueda pasa a la ordenación por palabras en milisegundos; un error real (entrada incorrecta) no lo deja en reposo y un éxito lo limpia. Al hub se le pregunta si una app está en marcha con un tiempo de espera de 0,5 s, separado de los 20 s que se permiten para calcular un vector. Los 256 últimos vectores de consulta se guardan en caché por (modelo guardado, texto normalizado). `queryEmbedding` en `/api/health` muestra el estado de cada proveedor, desde cuándo falla, su último error, su próximo reintento y los contadores de la caché.

### Rol de profesor (Profesor)
- Se activa en la cabecera o en Ajustes; el modo estudiante sigue igual.
- Clases y listas de alumnos con un nombre visible y correo electrónico opcional. Puedes pegar una lista o un listado CSV.
- Generación de exámenes desde tu banco y tu propio material, con citas: preguntas por tipo, puntos, mezcla de dificultad, versiones A-D, cabecera y exportación a PDF; los borradores se revisan antes de usarlos.
- Rúbricas editables por pregunta o examen, con propuestas del modelo o una plantilla cuando el modelo no está disponible. La escala de notas por defecto es de 0 a 10.
- Entregas por examen y clase. Introduce las respuestas objetivas en una cuadrícula o importa un CSV. Las respuestas abiertas pueden introducirse por escrito, desde un PDF con texto seleccionable o desde una foto transcrita por un modelo de visión. El profesor confirma las notas propuestas.
- Análisis de clase: acierto por pregunta y tema, opciones erróneas más comunes, criterios débiles, distribución de notas y un examen de «reforzar» construido con los temas débiles.
- Los registros de profesor se guardan y sincronizan por separado en local. La redacción de preguntas a partir de fuentes y la corrección de respuestas abiertas pueden devolver `no_model`. Se pueden montar exámenes con preguntas del banco y calificar respuestas objetivas mediante reglas.

### Matemáticas exactas
- Calculadora en la página de inicio y herramientas `math_*`: aritmética exacta, ecuaciones polinómicas hasta grado 4, derivación, integración (primitivas y definidas), límites, desarrollo y factorización de polinomios, tablas de valores y estadística descriptiva exacta.
- Sistemas lineales de hasta 12 ecuaciones y 8 incógnitas, con editor de matrices, clasificación de la solución (única, infinita, incompatible), soluciones exactas, rangos y verificación. Las operaciones con matrices incluyen inversa, determinante, forma escalonada reducida, producto, potencias, transpuesta y núcleo.
- Teoría de números: congruencias lineales y sistemas de congruencias, MCD/MCM/Bézout, conversión de enteros entre bases, fracciones continuas finitas.
- División y MCD de polinomios, fracciones parciales, series de Taylor racionales, interpolación exacta.
- Los resultados incluyen formas exactas y en LaTeX cuando procede, además de aproximaciones para resultados numéricos finitos. Los cálculos se ejecutan sin leer ni modificar los datos de estudio.

## Cómo ejecutarlo

Usa Python 3.11 o posterior con SQLite FTS5. Usa Node.js 22 para compilar la PWA o ejecutar las comprobaciones del frontend. La compilación genera `dist-hoard/`, que sirve el servidor Python.

Windows:

```powershell
git clone https://github.com/Luissalet/HypatiaHoard.git
cd HypatiaHoard
python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
npm install
npm run build
venv\Scripts\python -m hypatia   # http://127.0.0.1:5187
```

Linux y macOS:

```sh
git clone https://github.com/Luissalet/HypatiaHoard.git
cd HypatiaHoard
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
npm install
npm run build
venv/bin/python -m hypatia   # http://127.0.0.1:5187
```

Abre http://127.0.0.1:5187 o la URL que aparece al arrancar. El servidor escucha en `127.0.0.1` y comprueba los nombres de host y los orígenes de las peticiones. Un segundo arranque en el mismo puerto preferido detecta una instancia de Hypatia y avisa de que ya está en marcha.

Asignaturas:
- En la app, abre Marketplace e instala el paquete con su contraseña, o pulsa **Importar ZIP** si tienes un paquete sin cifrar.
- Desde un archivo: `python -m hypatia import-package "<archivo>.examcoach.enc" --password "..."` (o `--passwords-file` con un JSON `{"<id del paquete>": "<contraseña>"}`, o `HYPATIA_PACKAGE_PASSWORD`). Un `.examcoach.zip` sin cifrar no necesita contraseña.
- Desde otra instalación de Exam Coach, usa **Ajustes → Sincronización entre dispositivos → Descargar cambios** con su origen de sincronización configurado, o ejecuta `python -m hypatia import-backup examcoach-backup.json` con una copia completa.
- Desde el primer Hypatia (tarjetas), ejecuta `python -m hypatia migrate-hypatia "<base-de-datos-antigua>"`. Cada mazo se convierte en una asignatura.

| Variable | Por defecto | Significado |
|---|---|---|
| `HYPATIA_DATA_DIR` | `data/` | Base de datos, token, `backend.json`, subidas, salida del estudio, registros |
| `HYPATIA_RESOURCES_DIR` | `resources/` | PDF por asignatura, servidos en `/resources/` e indexados por el cuaderno |
| `HYPATIA_PORT` / `PORT`, `PORT_STRICT` | `5187`, modo estricto desactivado | `HYPATIA_PORT` tiene prioridad. Si el puerto preferido está ocupado, el servidor prueba puertos superiores. Pon `PORT_STRICT=1` para exigir el puerto configurado. |
| `HYPATIA_ALLOWED_HOSTS` | vacío | Hosts adicionales o sufijos con comodín como `*.example.org`, separados por comas |
| `HYPATIA_LLM_TIMEOUT_S` | `900` | Máximo que puede tardar una llamada al modelo |
| `HYPATIA_LLM_THINKING` / `HYPATIA_LLM_EFFORT` | `0` / sin definir | Nivel de razonamiento de las llamadas al modelo |
| `HYPATIA_NOTEBOOK_AUTOSCAN` | `1` | Pon `0` para omitir el escaneo de los recursos de las asignaturas al iniciar el cuaderno. |
| `SCRIBE_URL` / `FUNES_URL` | API de audio de Funes | Para preguntas a partir de clases grabadas, cambia la URL base de la API de audio (`SCRIBE_URL`) o la URL de la app de Funes (`FUNES_URL`). |
| `SCRIBE_TOKEN` / `SCRIBE_TOKEN_FILE` / `FUNES_AUDIO_TOKEN_FILE` | Archivo del token de audio de Funes | Cambia la credencial de la API de audio de Funes. |
| Hoard Link (`backend.json` en `HYPATIA_DATA_DIR`, `HOARD_*`) | | Configuración de modelos y Faustus. Los ajustes `podcast` de `backend.json` permiten elegir las voces. |

La PWA y el servidor local intercambian cambios del banco de estudio, incluidos los borrados, mediante revisiones. Los registros de profesor se sincronizan por separado y quedan fuera de las copias de seguridad de estudio.

El menú de donaciones lee `VITE_DONATION_PAYPAL_URL` y `VITE_DONATION_COFFEE_URL` del entorno de compilación. Pon las URL públicas en `.env.local` o en los ajustes de compilación del despliegue y vuelve a compilar. Si una variable está sin definir, `npm run build` busca una URL de ese proveedor en la compilación local anterior. Un valor vacío desactiva el enlace y mantiene visible su proveedor.

## Conexión con Faustus y el Hoard Hub

La herramienta de solo lectura `hypatia_link_health` acepta una llamada HTTP autenticada sin argumentos. Devuelve el ID y la versión de la app sin leer bancos de preguntas ni ejecutar modelos.

Declara su relevo de práctica oral, con el requisito de registrar la objeción como pregunta con respuesta de referencia en una asignatura, y el ensayo de objeciones que recibe una presentación editable y devuelve a Cicero los defectos de diapositiva.

- `faustus-plugin.json` es el manifiesto (`id: hypatia`, `HYPATIA_DIR` = esta carpeta). El puente stdio (`python mcp_server.py`) lee el catálogo desde `GET /api/agent/tools` y reenvía las llamadas de la app a `POST /api/agent/call` con el token Bearer de la app. Accede a los datos de la app mediante la API HTTP. `HYPATIA_URL` fija la dirección HTTP local (`http://127.0.0.1:5187` por defecto) y `HYPATIA_BRIDGE_AUTOSTART=0` desactiva su arranque automático en modo autónomo. Usa `HYPATIA_TOKEN` o `HYPATIA_TOKEN_FILE` para cambiar el token o su ubicación (`mcp-token` en `HYPATIA_DATA_DIR` por defecto).
- Herramientas de la app por grupos (consulta el [catálogo completo](docs/API.md#agent-tools-and-integration-endpoints)):
  - Estudio: asignaturas, temas, preguntas (buscar, leer, añadir, actualizar, borrar, sugerir), `cards_due`, `card_review`, `answer_grade`, `weak_topics`, `exam_mock`, `study_stats`, conceptos clave, lecciones (`lesson_from_document`, `lesson_get`, `concept_mastery`), páginas, entregas (`deliverable_add`), `subject_create`, `cards_import`, `study_plan`, `study_calendar_export`, `record_get`, `record_patch`.
  - Repaso oral: `oral_card_next`, `oral_card_answer`, `oral_speak`.
  - Ensayo de objeciones: `rehearsal_prepare`, `rehearsal_check`, `rehearsal_get`, `rehearsal_undo`.
  - Cuaderno: `notebook_sources`, `source_add`, `notebook_search`, `notebook_ask`, `studio_generate`, `studio_get`, `studio_to_questions`, `studio_list`, `tutor_turn`.
  - Pasajes y listas de práctica: `notebook_passage_card`, `notebook_bookmark_save`, `notebook_bookmarks`, `notebook_bookmark_remove`, `notebook_bookmarks_to_source`, `notebook_bookmarks_archive`, `notebook_citation_target`, `notebook_practice_sets`, `notebook_practice_set_save`, `notebook_practice_set_remove`, `notebook_practice_selection`.
  - Material de la familia: `notebook_family_search`, `notebook_family_add_excerpt`, `notebook_family_add_document`, `notebook_passage_related`, `notebook_studio_publish`, `notebook_studio_archive`, `study_locate` (la dirección de familia de un elemento de estudio o del cuaderno), `study_import_passages` (citas enviadas por otra app, a un cuaderno o a un informe existente), `family_delivery_get` (el recibo de una entrega recibida).
  - Informes de evidencias: `study_evidence_create`, `study_evidence_list`, `study_evidence_get`, `study_evidence_revise`, `study_evidence_history`, `study_evidence_compare`, `study_evidence_markdown`, `study_evidence_archive`, `study_evidence_publish`, `study_evidence_related`, `study_evidence_review_card`, `study_evidence_start_review`, `study_evidence_send`, `study_evidence_send_status`, `study_evidence_proof_status`, `study_evidence_proof_record`, `study_evidence_proof_check`, `study_evidence_identity`, `study_evidence_check`, `study_evidence_refresh`.
  - Profesor: clases, alumnos, `exam_generate` (tarea), revisión y exportación a PDF de exámenes, rúbricas, lotes de corrección y entregas, análisis de clase.
  - Matemáticas: `math_compute`, `math_values`, `math_linear_system`, `math_statistics`, `math_matrix`, `math_polynomial_division`, `math_polynomial_gcd`, `math_partial_fractions`, `math_rational_taylor`, `math_continued_fraction`, `math_linear_congruence`, `math_congruence_system`, `math_integer_pair` y otras.
  - Alias de tarjetas del primer Hypatia: `cards_add`, `decks_list`. Las tarjetas importadas pueden conservar una referencia a la fuente.
- El panel común de Faustus está en todas las vistas principales y recibe la vista actual, los ids reales de los objetos, la selección y los campos del editor sin guardar. Las conversaciones del cuaderno se pueden continuar en Faustus.
- Servicios de la familia: Prospero's Hoard pone la voz. Para transcribir en el repaso oral se prueba primero Funes's Hoard. Si falla, se prueba Prospero's Hoard salvo que la petición indique que el Hub no está disponible. Si aún hace falta transcribir, se puede recurrir a `faster_whisper` local cuando esté disponible. `GET /api/family/agenda` devuelve fechas de examen, entregas pendientes, tarjetas por repasar y días del plan de estudio. Las tareas de profesor publican eventos en el bus de la familia.
- Materiales: asignaturas, fuentes, material de estudio, informes, exámenes y entregas se listan, se ven y se exportan para las demás apps (`GET /api/family/things`, `/preview` y `/api/family/material`). Una asignatura sale como tarjetas en CSV o JSON, como texto o como calendario. Recibe documentos, páginas, pasajes con su cita y tablas, que se convierten en tarjetas con `cards_import`.
- Gestos: Espacio enseña una asignatura, pregunta, examen, concepto, fuente o entrega; Ctrl K actúa sobre lo elegido o lleva a cualquier sitio de la app; las filas se arrastran a otras apps y a la bandeja.
- De dónde salen las preguntas: `study_origins` (`POST /api/study/origins`) vuelve a leer los originales por el Hub, del archivo o de la fuente del cuaderno, y deja las diferencias como propuesta.
- Propuestas: un agente puede cambiar una asignatura en una rama (`_mode: "propose"` o `proposal_open`). Cada corrección, pregunta nueva o pregunta retirada se conserva o se descarta por separado y se puede deshacer. Una pregunta que vuelve recupera su historial de repaso.
- Relacionado en la familia: en la pestaña Fuentes del cuaderno, el título de una fuente abre (y cierra) lo que saben de ella las otras apps de la familia (enlaces guardados, actas, papeles, descubrimientos…), agrupado por app y con cada entrada abriendo el sitio exacto en su app. La página solo envía la URI de la fuente en la memoria (`hoard://hypatia/document/<id>`) y su título; el servidor construye la consulta a partir de la fuente indexada (su título y el principio de su texto, del que solo llegan a la memoria de la familia unas pocas palabras distintivas) y fija el ámbito: esfera personal sin proyecto y, para una fuente conocida, una segunda consulta en el proyecto propio de la asignatura dentro de esa esfera (`hypatia:<asignatura>`), fusionadas con una entrada por documento y primero las del proyecto; Hypatia queda fuera y nunca se mezclan esferas. Una fuente aún sin indexar se rechaza a propósito (`reason: "declined"`, sin consultar la memoria). El elemento recibe el título de la fuente como `item-title`. Rutas: `GET /api/family/related` (`hypatia/family_related.py`), `GET /api/family/related/open` y `GET /api/family/related.js` (el elemento común `<hoard-related>`).
- Enlaces de la familia: cada `hoard://app/tipo/id` escrito en una respuesta del cuaderno, un mensaje del chat o una nota de Estudio se convierte en un enlace compacto «app · título» que abre el sitio exacto en la app que lo guarda (el `uri-links.js` común, cargado una vez por `src/ui/components/notebook/familyLinks.ts` desde `CitedMarkdown`). Rutas: `GET`/`POST /api/family/open`, `GET /api/family/open/describe` y `GET /api/family/uri-links.js` (`fam_open`, montado por `hypatia/family_related.py`). Al abrir por su dirección un elemento de Estudio en el móvil, la tarjeta seleccionada y su vista quedan en pantalla.
- Abrir por URI: los resultados de la familia abren la fuente o el pasaje citado, la pregunta, la asignatura, el tema, el concepto, el examen, la sesión de práctica, el entregable, el chat o el resultado de Estudio. Una cita abre su conversación o el resultado de Estudio. La ficha permite copiar su dirección.
- El manifiesto declara `exam-study-plan`, `hoard-study-cards` y `notes-from-templates` de la biblioteca de skills de la familia. Usa `skills_list` y `skill_read` para consultar y leer las skills disponibles.
- Referencia de la API HTTP y de registros: [docs/API.md](docs/API.md).

## Estructura del proyecto

| Ruta | Contenido |
| --- | --- |
| `hypatia/` | Servidor Python: API, banco, planificación, calificación, cuaderno, profesor, matemáticas, sincronización |
| `src/` | App React/TypeScript (Vite) |
| `dist-hoard/` | PWA compilada que sirve el servidor Python (ignorada por Git) |
| `mcp_server.py` | Puente MCP por stdio |
| `faustus-plugin.json` | Manifiesto del plugin de Faustus |
| `resources/` | PDF por asignatura (ignorado por git) |
| `data/` | Base de datos y token (ignorado por git) |
| `tests/` | Pruebas |
| `docs/` | Referencia de la API |

## Desarrollo

Ejecuta `npm ci` antes de pytest para instalar las dependencias de las pruebas de paridad del frontend. Las pruebas de migración crean una base antigua a partir de un esquema incluido en las pruebas.

```bat
venv\Scripts\pip install pytest reportlab
venv\Scripts\python -m pytest -q tests
npx tsc --noEmit
```

Las pruebas de la app usan almacenamiento temporal y servicios simulados. Algunas pruebas del cliente de modelos usan un servidor HTTP simulado en la interfaz local. La licencia MIT está en [LICENSE](LICENSE).
