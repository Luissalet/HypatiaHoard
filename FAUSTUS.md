# Hypatia desde Faustus

Hypatia reúne asignaturas, preguntas, repaso espaciado y un cuaderno de fuentes. Faustus puede buscar preguntas, practicar con el banco, registrar repasos y trabajar con apuntes mediante las herramientas MCP. El cuaderno recupera fragmentos y los cita en respuestas y materiales de estudio.

`notebook_search` busca en una asignatura si se le pasa `subject`. También admite tema y fuentes en ese ámbito. Si se omite `subject`, busca por palabras en la biblioteca indexada y devuelve la asignatura, página, extracto y dirección de cada fragmento. La búsqueda transversal se ejecuta en el índice local y no necesita un modelo.

La interfaz ofrece esta búsqueda en **Pasajes**, en el inicio. La API la expone como `GET /api/notebook/library/search?q=...`, con filtro opcional `subject` por identificador. Los resultados abren el pasaje en el cuaderno.
