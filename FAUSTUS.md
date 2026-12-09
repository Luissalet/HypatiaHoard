# Hypatia desde Faustus

Hypatia reúne asignaturas, preguntas, repaso espaciado y un cuaderno de fuentes. Faustus puede buscar preguntas, practicar con el banco, registrar repasos y trabajar con apuntes mediante las herramientas MCP. El cuaderno recupera fragmentos y los cita en respuestas y materiales de estudio.

`notebook_search` busca en una asignatura si se le pasa `subject`. También admite tema y fuentes en ese ámbito. Si se omite `subject`, busca por palabras en la biblioteca indexada y devuelve la asignatura, página, extracto y dirección de cada fragmento. La búsqueda transversal se ejecuta en el índice local y no necesita un modelo.

La interfaz ofrece esta búsqueda en **Pasajes**, en el inicio. La API la expone como `GET /api/notebook/library/search?q=...`, con filtro opcional `subject` por identificador. Los resultados abren el pasaje en el cuaderno.

`notebook_passage_card` crea una tarjeta a partir de los identificadores `sourceId` y `chunkId` devueltos por la búsqueda transversal. Recibe `source_id`, `chunk_id`, `prompt` y una respuesta opcional. En la interfaz, el control **Crear tarjeta** aparece junto al pasaje. La API ofrece la misma acción en `POST /api/notebook/library/passage-card`.

`notebook_bookmark_save` guarda un pasaje y una nota opcional. `notebook_bookmarks` lista los pasajes guardados y sus direcciones. `notebook_bookmark_remove` retira una referencia. La interfaz los muestra en **Guardados** y la API los gestiona en `/api/notebook/library/bookmarks`. `notebook_bookmarks_to_source` reúne los pasajes elegidos, sus notas y citas en una fuente de la asignatura. En la interfaz se hace desde **Reunir pasajes**.

`notebook_family_search` consulta la memoria central personal y devuelve direcciones de otras aplicaciones. `notebook_family_add_excerpt` incorpora un extracto a una asignatura y conserva la dirección del original. La interfaz ofrece estas acciones en **Familia**, donde también se puede pegar una dirección y abrirla directamente. Las rutas son `GET /api/notebook/library/family` y `POST /api/notebook/library/family/excerpt`. `notebook_bookmarks_archive` y `POST /api/notebook/library/bookmarks/archive` crean en Kafka un documento con los pasajes guardados, sus notas y los enlaces al cuaderno. Desde **Guardados** se puede abrir el documento al terminar.

`notebook_citation_target` y `POST /api/notebook/library/citation-target` resuelven el pasaje de una cita o devuelven la fuente cuando hay dudas. `notebook_passage_related` y `POST /api/notebook/library/passage/related` consultan la memoria a partir de un pasaje concreto. Desde **Ver relacionados** se puede abrir el original o añadir un extracto a la misma asignatura. `notebook_family_add_document` y `POST /api/notebook/library/family/document` incorporan las páginas de texto que devuelve Kafka y conservan la dirección exacta de cada una.

`notebook_studio_publish` publica una guía o un glosario terminado en el ámbito de su asignatura. Devuelve su dirección y el estado de envío. La interfaz ofrece **Publicar en la memoria central** en el material de Estudio. La API ofrece `POST /api/notebook/library/studio/{item_id}/publish`. `notebook_studio_archive` y `POST /api/notebook/library/studio/{item_id}/archive` archivan el material en Kafka y devuelven la dirección del documento creado o ya existente.

`notebook_practice_selection` y `POST /api/study/selection` abren una sesión ordinaria de práctica con preguntas seleccionadas de una o varias asignaturas. En el inicio se accede desde los resultados de preguntas. **Ver selección** muestra las preguntas que siguen marcadas de las distintas consultas y permite quitarlas. `notebook_practice_sets`, `notebook_practice_set_save` y `notebook_practice_set_remove` gestionan las listas con nombre que se muestran en **Listas de práctica**. La API ofrece `GET` y `POST /api/study/practice-sets` y `DELETE /api/study/practice-sets/{id}`.

`study_evidence_create`, `study_evidence_list` y `study_evidence_get` crean y consultan los informes de **Evidencias**. El informe conserva los pasajes anotados y queda disponible como fuente en su asignatura. La API los ofrece en `/api/notebook/library/evidence`.
