<img src="app-icon.png" width="96" alt="">

# Hypatia's Hoard

A local study app with spaced repetition, a notebook over your own sources, exact math and a teacher role, driven by an assistant through MCP. It is the second version of Exam Coach. [Español](README.es.md)

## What it is

Hypatia's Hoard runs the Exam Coach study app as a PWA with a local Python server (`hypatia/`) at `http://127.0.0.1:5187` by default. The server keeps study data in SQLite and syncs it with the app's IndexedDB. It adds assistant control over MCP, a teacher role, a notebook over your sources and an exact-math engine. The study interface is primarily in Spanish.

The server uses the configured models through Hoard Link (vendored in `hypatia/hoard_link/`) and reports when a required model is unavailable. The browser's question extraction also supports separately configured providers. Prospero's Hoard provides podcast voices, Borges's Hoard supplies notebook embeddings and Kafka's Hoard reads scanned PDFs for the notebook. Notebook search can use text matching when embeddings are unavailable.

Install subject packages from the Marketplace or from a file. Local study records and extracted subject resources use `data/` and `resources/` by default. Git ignores those folders and `.examcoach.enc` and `.examcoach.zip` packages.

## What it does

### Study
- Subjects, topics and four question types (test, open answer, fill-in, practical) with Markdown and LaTeX.
- Practice sessions: random, all questions, missed questions, by topic, smart spaced repetition and timed exams. Flashcards and mixed practice across subjects.
- Spaced repetition with SM-2 or FSRS-5 (desired retention 70-97 %); cards keep their SM-2 history and the assistant grades with the same scheduler.
- Today: what is due, unfinished sessions, the days ahead with their exams and deliverables, and every subject with its progress, in one screen.
- Questions that keep up with their original: cards from a table of another app and lessons from a document remember where they came from. When the original changes, each question it touches gets a correction to keep or discard, new rows or passages arrive as new questions, and the review history stays. It needs no model.
- Statistics, weak topics, key concepts, activities and deliverables.
- In **Cuaderno → Lecciones**, choose an indexed source to preview a lesson with verbatim summaries and up to two fill-in exercises per page or passage. Saving adds the exercises to spaced review. After answering, open the verified passage or try another example when available.
- Guided lessons split a document into sections and create a question per key concept, with a reading flow and mastery per concept. In the notebook, paste text or upload a PDF with selectable text, plain text or Markdown. `lesson_from_document` also accepts local file paths such as DOCX and EPUB. Lessons can extract concepts by rule when the model is unavailable.
- Page cards: sanitised HTML lessons graded like any card.
- Study calendar: filter deliverables and exams by date range, subject and completion, then preview and download the selection as an iCalendar (`.ics`) file.
- Read or listen to a topic's PDF from the subject. PDF tools can merge, split, extract or rotate pages, turn images into a PDF, add a watermark and edit metadata.

### Oral review
- Turn on **Revisar la transcripción y confirmar la nota** before starting. Use **Corregir transcripción** to edit the answer and **Volver a evaluar** to preview it again. Choose a grade to schedule one review. Repeated passages are flagged, and a model quotation is shown only when found verbatim in the answer.
- Due cards are read aloud. Answer with a microphone, an audio file or typed text. When the language model is available, it grades by meaning, including paraphrases and synonyms.
- Feedback is spoken, the grade is recorded in the schedule and the next card follows by itself. Keyboard and voice commands (repeat, next, stop, "I don't know") work without the mouse.
- Without a language model, test and fill-in cards are graded by rule and open cards ask you for the grade.

### Objection rehearsal
- A presentation from Cicero's Hoard becomes a subject with one topic per slide and one hard question per objection, each with the answer the slide must support and the verbatim evidence from its sources. The objections can be written by hand or drafted by the language model from the slides and their sources.
- Each slide's text and speaker notes are checked against its objections; the slides that do not hold go back to Cicero as defects, and checking again after the fix closes them there. When a source a slide cites changes (a new revision of the report or of its data), the next check writes that slide's objections again against the sources as they are now and says which ones it rewrote. If no model answers at that moment, only their quotes are checked and the objection stays pending: it is not judged against the old answer, its defect stays in Cicero as it was, and the next check writes it again even if the source does not change again. Undoing the check restores them. The same questions can be rehearsed aloud with the oral review.

### Study plan
- A day-by-day plan until the exam: scheduled reviews, new cards spread by topic, a weekly timed mock and one before the exam, weighted to weak topics, and a final review. Set the exam date, daily minutes, rest days and mock size; overloaded days are flagged. No model is involved.

Select questions in the home search to start a practice session across subjects. Use **Review selection** to inspect or remove questions from earlier searches. Save the selection under **Practice sets** to practise it again in a new session.

### Notebook over your sources

Search or filter reports by subject under **Evidence**. Use **Latest revisions only** to keep one result per branch. Build a report from saved passages, keeping their notes and links alongside a claim and open questions. When creating or revising a report, select citations from other reports and reopen their original notes. Turn an open question into a study card with a reference answer and a link back to its evidence. Practise the saved cards together from the report. Copy the report’s family address to reopen the report itself. A cited passage has its own address to open the report on that passage. Use **Find citations** next to the claim to jump to a passage by page, excerpt, title or note. Move to the previous or next citation from the focused passage. Prepare a linked revision when you change the claim, questions or passages. Choose which existing citations to keep and in what order. Edit or remove their notes in the new revision. **Edit this note** opens the editor from a focused citation and returns to that citation after saving. Open earlier, later and parallel revisions from the report history. Compare two revisions to see what changed and jump to a citation in the corresponding version. Use **Check the citations still hold** to compare every passage with its source as it is now. An edited file is read again, and a corrected passage shows its present text. Save a linked revision with that text in one step. Download an annotated revision or a focused citation as Markdown with links to its citations and original sources. Archive a revision as a family document with its notes, citations and a link back. Open related material or add an excerpt to the report’s subject. Publish it to central memory with its citations and original revisions. Passages sent by other apps appear there with their original page or fragment and revision. A delivery to an existing report creates a linked revision. **Open delivery origin** returns to the exact location supplied by the sender. Use **Go to delivery** to open the form from the claim or **Send this citation** to open it with just that passage selected. Send the citations you choose to the family as a discovery, a case hypothesis or an editable draft, and open the result from its receipt. New receipts also show the claim and link back to each passage sent. Reuse a previous destination from this revision or the immediately preceding one.

**Result check** in a report keeps three facts apart: the published manuscript (statement, version, link), the formalization available (link, local folder or file, the declaration that states the result, declared coverage) and the local check actually run here with Lean (passed, failed or not run, holes such as `sorry`, extra axioms, whether the named declaration is in the files, tool version). A formal file on its own never counts as proof. A run that compiles is tied to the statement only through the named declaration, and it goes stale when the statement, version, links, coverage, declaration, path or files change, or when the files are gone. A new revision of the report starts from the previous record and shows the earlier run as stale if its statement changed.

To check a trusted standalone `.lean` file, Hypatia first looks for Lean on PATH. It can also use an official distribution unpacked under `tools/lean` in the data directory, with the executable in `tools/lean/bin`. This option leaves PATH unchanged and skips projects with `lakefile.lean`, `lakefile.toml` or `lean-toolchain`. Projects require user-installed tools. The `proofCheckers` field in `GET /api/health` reports the source of each tool without running it.

**Check equality** separately compares both sides of the complete statement as a polynomial identity in x over the rationals. For example, `(x+1/2)^2 = x^2+x+1/4`. Its receipt includes the exact difference and belongs to that revision. The history also compares statements, manuscript versions and links.

From **Saved**, archive selected passages and their notes as a family document with links to the original passages.

Use **Find related materials** on a passage to open matching items from the family or add an excerpt to the same subject. In a citation, **Open in notebook** takes you to the indexed passage or its source.
- Choose **Passages** in the home search to find text across the indexed library. Filter by subject and open the matching passage directly.
- Create a practice card from a passage. The card keeps a link to the source and uses the selected passage as its answer when you leave the answer blank.
- Save a passage with an optional note and reopen it from **Saved** in the home search. Select several saved passages to create an indexed source with their notes and citations.
- Use **Family** in the home search to find material in central memory or open a pasted family address directly. Open the original or add an excerpt to a subject notebook with its source address. Archived Kafka documents can also be added using the extracted pages supplied by the archive.
- Publish a finished study guide or glossary to central memory in the subject’s scope. The published address opens the original study item. Archive that material in Kafka as a document with a link back to the original.
- Search PDF, Markdown, plain-text and DOCX sources. Ask for cited answers, generate study guides, briefings, FAQs, glossaries, timelines, a mind map or a two-voice audio overview, and practise with a Socratic tutor.
- Turn a finished FAQ into practice questions, a glossary into key concepts, or a guide, briefing or timeline into a review page.
- In practice, newly converted FAQ questions with an unambiguous citation link back to the exact indexed passage after you answer. Add another question from the same passage or page to the end of the session when one is available in your bank. If the source was removed or the passage changed, the app explains why the link is unavailable. Exam mode hides this feedback.

Choose how notebook search is answered: `local` (default, unchanged), `shadow` or `mopple`. With `shadow` the local library still answers every search, and the same question is also sent in the background to Mopple's Hoard (the family's central memory) so the two answers can be compared. Each comparison is one line in `data/mopple-shadow.jsonl` (capped) and the summary is in `knowledgeBackend` of `/api/health`. A slow or missing Mopple never delays or changes an answer. With `mopple` Mopple ranks and the local library answers: the question goes to Mopple in the subject's scope, asking for passages when Mopple supports it and for documents otherwise; each hit's chunk id is read from its locator, the passage is loaded from the local database in Mopple's order, chunks that no longer exist or fall outside the topic or chosen sources are dropped, and missing places are filled with the best lexical local passages of the documents Mopple named. The answer has exactly the local shape. When Mopple answers, the full local search (whose slow step is embedding the query) is not run at all; it runs only when its answer is needed. If Mopple fails, takes more than 2.5 s, already has 4 questions waiting or finds nothing where the local search finds something, the local answer is served and counted; `knowledgeBackend` in `/api/health` then also shows `servedByMopple`, `fallbacks`, `lastFallbackReason`, `lastMoppleMs` and `timeoutS`. Change it without a restart with `PUT /api/settings/knowledge-backend` and the body `{"backend": "shadow"}` (bearer token from `data/mcp-token`; `GET` on the same route reads it) or with the `knowledge_backend` agent tool; it is saved in the app database and applies to the next search. If `HYPATIA_KNOWLEDGE_BACKEND` is set it wins over the saved value. An unknown value is refused with an error and nothing changes. `knowledgeBackend.source` in `/api/health` says where the value comes from: `env`, `setting` or `default`.

Shadow log row (`data/mopple-shadow.jsonl`, one JSON object per line): `at`, `query_sha` (first 12 hex characters of the SHA-256 of the trimmed, lower-cased question) and `query_len` (never the question), `subject`, `lane` (`subject`: the whole library; `topic`: narrowed to a topic; `sources`: narrowed to chosen sources), `k`, `local` (local source ids in rank order), `localMs`, `moppleMs`, `error`, `mopple` (Mopple's source ids within the scope), `mopplePassages` (`sourceId`, `ord`), `overlap` and `local_recall` (the same number: the share of the local source ids Mopple also lists; `null` when the local answer is empty or the call failed), `missingInMopple`, `missingLocally`, `unmapped`, `outOfScope`. Every call to Mopple goes through the shared client's public `recall` (passages with `granularity: "passage"`).

The local search embeds each query to rerank its lexical candidates. Three providers are tried in order: Mopple's Hoard (only when its model is the model of the vectors already stored; otherwise it is skipped, since vectors of two models cannot be compared), Borges's Hoard (the family embedder), and the app's own Hoard Link backend. When the meaning cannot count, the search goes by words and says so: `words_only` (`wordsOnly` in `/api/notebook/search`) is `other_model` when the stored vectors were made by another model, `no_model` when nothing embeds the query now, and `not_indexed` when the sources have no vectors yet; the first two also go in `note`. Vectors of another model are made again in the background as soon as a search finds them, and meanwhile the ones already made with the model in use count. The library keeps to one model: while the family's embedder is stopped, the app's own backend only embeds if every stored vector is its own. A provider that is not there (app or hub down, nothing resolved, connection refused, timeout) is not asked again for 60 s, so the search falls back to lexical ranking in milliseconds; a real error (bad input) does not put it to rest, and a success clears it. The hub is asked whether an app runs with a 0.5 s timeout, separate from the 20 s allowed to compute a vector. The last 256 query vectors are cached by (stored model, normalized text). `queryEmbedding` in `/api/health` shows each provider's state, when it started failing, its last error, its next retry, and the cache counters.

### Teacher role (Profesor)
- Switch it on in the header or in Settings; student mode stays as it is.
- Classes and student rosters with a display name and optional email. Paste a list or a CSV roster.
- Exam generation from your bank and your own material, with citations: questions per type, points, difficulty mix, versions A-D, header and PDF export; drafts are reviewed before use.
- Editable rubrics per question or exam, with model proposals or a preset template when the model is unavailable. Grades default to a 0–10 scale.
- Submissions per exam and class. Enter objective answers in a grid or import a CSV. Open answers can use typed text, a PDF with selectable text or a photo transcribed by a vision model. The teacher confirms proposed grades.
- Class analysis: success per question and topic, common wrong options, weak criteria, grade distribution, and a "reinforce" practice exam built from the weak topics.
- Teacher records use separate local storage and sync. Drafting questions from sources and grading open answers can return `no_model`, while exams can still be assembled from the question bank and objective answers can be scored by rule.

### Exact math
- Calculator on the home page and `math_*` tools: exact arithmetic, polynomial equations up to degree 4, differentiation, integration (primitives and definite), limits, polynomial expand and factor, tables of values, exact descriptive statistics.
- Linear systems up to 12 equations and 8 unknowns, with a matrix editor, solution classification (unique, infinite, inconsistent), exact solutions, ranks and verification. Matrix operations include inverse, determinant, reduced row echelon form, product, powers, transpose and nullspace.
- Number theory: linear congruences and congruence systems, gcd/lcm/Bézout, integer base conversion, finite continued fractions.
- Polynomial division and gcd, partial fractions, rational Taylor series, exact interpolation.
- Results give exact and LaTeX forms where applicable, plus numerical approximations for finite numeric results. Calculations run without reading or changing study data.

## How to run it

Use Python 3.11+ with SQLite FTS5. Use Node.js 22 to build the PWA or run frontend checks. The build writes `dist-hoard/`, which the Python server serves.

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

Linux and macOS:

```sh
git clone https://github.com/Luissalet/HypatiaHoard.git
cd HypatiaHoard
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
npm install
npm run build
venv/bin/python -m hypatia   # http://127.0.0.1:5187
```

Open http://127.0.0.1:5187 or the URL printed at startup. The server listens on `127.0.0.1` and checks host names and request origins. A second start on the same preferred port detects an existing Hypatia instance and reports that it is already running.

Subjects:
- From the app, open Marketplace and install with the package password, or use **Import ZIP** for an unencrypted package.
- From a file: `python -m hypatia import-package "<file>.examcoach.enc" --password "..."` (or `--passwords-file` with a JSON `{"<package id>": "<password>"}`, or `HYPATIA_PACKAGE_PASSWORD`). An unencrypted `.examcoach.zip` needs no password.
- From another Exam Coach installation, use **Ajustes → Sincronización entre dispositivos → Descargar cambios** (Settings → Sync across devices → Download changes) with its configured sync source, or run `python -m hypatia import-backup examcoach-backup.json` with a full backup.
- From the first Hypatia (flashcards), run `python -m hypatia migrate-hypatia "<legacy-database>"`. Each deck becomes a subject.

| Variable | Default | Meaning |
|---|---|---|
| `HYPATIA_DATA_DIR` | `data/` | Database, token, `backend.json`, uploads, studio output, logs |
| `HYPATIA_RESOURCES_DIR` | `resources/` | Per-subject PDFs, served at `/resources/` and indexed by the notebook |
| `HYPATIA_PORT` / `PORT`, `PORT_STRICT` | `5187`, strict mode off | `HYPATIA_PORT` takes precedence. The server tries higher ports if the preferred port is in use. Set `PORT_STRICT=1` to require the configured port. |
| `HYPATIA_ALLOWED_HOSTS` | empty | Comma-separated extra host names or wildcard suffixes such as `*.example.org` |
| `HYPATIA_LLM_TIMEOUT_S` | `900` | Longest a model call may take |
| `HYPATIA_LLM_THINKING` / `HYPATIA_LLM_EFFORT` | `0` / unset | Reasoning level for model calls |
| `HYPATIA_NOTEBOOK_AUTOSCAN` | `1` | Set to `0` to skip scanning subjects' resources when the notebook starts. |
| `SCRIBE_URL` / `FUNES_URL` | Funes audio endpoint | Override the audio API base URL (`SCRIBE_URL`) or the Funes app URL (`FUNES_URL`) for questions from recorded classes. |
| `SCRIBE_TOKEN` / `SCRIBE_TOKEN_FILE` / `FUNES_AUDIO_TOKEN_FILE` | Funes audio token file | Override the credential for the Funes audio API. |
| Hoard Link (`backend.json` in `HYPATIA_DATA_DIR`, `HOARD_*`) | | Model and Faustus configuration. The `podcast` settings in `backend.json` select the voices. |

The PWA and local server push and pull changes to the study bank, including deletions, using revisions. Teacher records have a separate sync stream and stay out of study backups.

The donation menu reads `VITE_DONATION_PAYPAL_URL` and `VITE_DONATION_COFFEE_URL` from the build environment. Set the public URLs in `.env.local` or the deployment's build settings and rebuild. For an unset variable, `npm run build` looks for a matching provider URL in the previous local build. An empty value disables the link and leaves its provider visible.

## Connection with Faustus and Hoard Hub

The read-only `hypatia_link_health` tool takes no arguments. Its authenticated HTTP call returns the app ID and version without reading question banks or running models.

Declares its oral-practice handoff with the requirement to register an objection as a question with a reference answer in a subject, and the objection rehearsal that takes an editable deck and returns slide defects to Cicero.

- `faustus-plugin.json` is the manifest (`id: hypatia`, `HYPATIA_DIR` = this folder). The stdio bridge (`python mcp_server.py`) reads the catalog from `GET /api/agent/tools` and forwards app calls to `POST /api/agent/call` with the app's Bearer token. It uses the HTTP API for all app data. `HYPATIA_URL` sets the local HTTP address (default `http://127.0.0.1:5187`), and `HYPATIA_BRIDGE_AUTOSTART=0` disables its standalone autostart. Set `HYPATIA_TOKEN` or `HYPATIA_TOKEN_FILE` to override the token or its location (default `mcp-token` in `HYPATIA_DATA_DIR`).
- App tools by group (see the [full catalog](docs/API.md#agent-tools-and-integration-endpoints)):
  - Study: subjects, topics, questions (search, get, add, update, delete, suggest), `cards_due`, `card_review`, `answer_grade`, `weak_topics`, `exam_mock`, `study_stats`, key concepts, lessons (`lesson_from_document`, `lesson_get`, `concept_mastery`), pages, deliverables (`deliverable_add`), `subject_create`, `cards_import`, `study_plan`, `study_calendar_export`, `record_get`, `record_patch`.
  - Oral review: `oral_card_next`, `oral_card_answer`, `oral_speak`.
  - Objection rehearsal: `rehearsal_prepare`, `rehearsal_check`, `rehearsal_get`, `rehearsal_undo`.
  - Notebook: `notebook_sources`, `source_add`, `notebook_search`, `notebook_ask`, `studio_generate`, `studio_get`, `studio_to_questions`, `studio_list`, `tutor_turn`.
  - Passages and practice sets: `notebook_passage_card`, `notebook_bookmark_save`, `notebook_bookmarks`, `notebook_bookmark_remove`, `notebook_bookmarks_to_source`, `notebook_bookmarks_archive`, `notebook_citation_target`, `notebook_practice_sets`, `notebook_practice_set_save`, `notebook_practice_set_remove`, `notebook_practice_selection`.
  - Family material: `notebook_family_search`, `notebook_family_add_excerpt`, `notebook_family_add_document`, `notebook_passage_related`, `notebook_studio_publish`, `notebook_studio_archive`, `study_locate` (the family address of a study or notebook item), `study_import_passages` (quotes sent by another app, into a notebook or an existing report), `family_delivery_get` (the receipt of a received delivery).
  - Evidence reports: `study_evidence_create`, `study_evidence_list`, `study_evidence_get`, `study_evidence_revise`, `study_evidence_history`, `study_evidence_compare`, `study_evidence_markdown`, `study_evidence_archive`, `study_evidence_publish`, `study_evidence_related`, `study_evidence_review_card`, `study_evidence_start_review`, `study_evidence_send`, `study_evidence_send_status`, `study_evidence_proof_status`, `study_evidence_proof_record`, `study_evidence_proof_check`, `study_evidence_identity`, `study_evidence_check`, `study_evidence_refresh`.
  - Teacher: classes, students, `exam_generate` (job), exam review and PDF export, rubrics, grading batches and submissions, class analysis.
  - Math: `math_compute`, `math_values`, `math_linear_system`, `math_statistics`, `math_matrix`, `math_polynomial_division`, `math_polynomial_gcd`, `math_partial_fractions`, `math_rational_taylor`, `math_continued_fraction`, `math_linear_congruence`, `math_congruence_system`, `math_integer_pair` and others.
  - Flashcard aliases for the first Hypatia: `cards_add`, `decks_list`. Card imports can keep a source reference.
- The shared Faustus panel is on every main view and receives the current view, real object ids, selection and unsaved editor fields. Notebook conversations can be continued in Faustus.
- Family services: Prospero's Hoard speaks. Oral review tries Funes's Hoard for transcription. If Funes fails, it tries Prospero's Hoard unless the request reports that the Hub is unavailable. If transcription is still needed, it can fall back to local `faster_whisper` when available. `GET /api/family/agenda` reports exam dates, pending deliverables, due reviews and study-plan days. Teacher jobs publish events on the family bus.
- Materials: subjects, sources, study material, reports, exams and deliverables can be listed, previewed and exported for the other apps (`GET /api/family/things`, `/preview` and `/api/family/material`). A subject comes out as cards in CSV or JSON, as text or as a calendar. It takes documents, pages, passages with their source and tables, which `cards_import` turns into cards.
- Gestures: Space shows a subject, question, exam, concept, source or deliverable; Ctrl K acts on what is selected or goes anywhere in the app; rows can be dragged to other apps and to the tray.
- Where questions come from: `study_origins` (`POST /api/study/origins`) reads the originals again through the Hub, or from the file or notebook source, and leaves the differences as a proposal.
- Proposals: an agent can change a subject apart (`_mode: "propose"` or `proposal_open`). Each correction, new question or removed question is kept or discarded on its own and can be undone. A question that comes back recovers its review history.
- Related across the family: in the notebook's Sources tab, the title of a source opens (and closes) what the other apps of the family know about it (saved links, meeting minutes, paperwork, discoveries...), grouped by app, each entry opening the exact place in its app. The page sends only the source's memory URI (`hoard://hypatia/document/<id>`) and title; the server builds the question from the indexed source (its title and the start of its text, of which only a few distinctive words reach the family memory) and fixes the scope: the personal sphere without a project, plus (for a known source) a second question in the subject's own project of that sphere (`hypatia:<subject>`), merged with one entry per document and the project's items first; Hypatia itself is left out and spheres are never mixed. A source that is not indexed yet is declined on purpose (`reason: "declined"`, the memory is not asked). The element gets the source's title as `item-title`. Routes: `GET /api/family/related` (`hypatia/family_related.py`), `GET /api/family/related/open` and `GET /api/family/related.js` (the shared `<hoard-related>` element).
- Family links: every `hoard://app/type/id` written in a notebook answer, a chat message or a Studio note becomes a compact link «app · title» that opens the exact place in the app that owns it (the shared `uri-links.js`, loaded once by `src/ui/components/notebook/familyLinks.ts` from `CitedMarkdown`). Routes: `GET`/`POST /api/family/open`, `GET /api/family/open/describe` and `GET /api/family/uri-links.js` (`fam_open`, mounted by `hypatia/family_related.py`). Opening a Studio item by its address on a phone brings the selected card and its view on screen.
- Open by URI: family results open the exact notebook source or cited passage, question, subject, topic, concept, exam, practice session, deliverable, chat or Studio item. A citation opens its conversation or Studio output. Use the item's copy action to share its address.
- The manifest declares `exam-study-plan`, `hoard-study-cards` and `notes-from-templates` from the family skill library. Use `skills_list` and `skill_read` to discover and read the available skills.
- HTTP and record API reference: [docs/API.md](docs/API.md).

## Project layout

| Path | Contents |
| --- | --- |
| `hypatia/` | Python server: API, bank, scheduling, grading, notebook, teacher, math, sync |
| `src/` | React/TypeScript app (Vite) |
| `dist-hoard/` | Built PWA served by the Python server (ignored by Git) |
| `mcp_server.py` | MCP stdio bridge |
| `faustus-plugin.json` | Faustus plugin manifest |
| `resources/` | Per-subject PDFs (ignored by git) |
| `data/` | Database and token (ignored by git) |
| `tests/` | Test suite |
| `docs/` | API reference |

## Development

Run `npm ci` before pytest so the frontend parity checks have their dependencies. The migration tests build a legacy database from a schema in the tests.

```bat
venv\Scripts\pip install pytest reportlab
venv\Scripts\python -m pytest -q tests
npx tsc --noEmit
```

The app fixtures use temporary storage and test doubles. Some model-client tests use a mock HTTP server on loopback. See [LICENSE](LICENSE) for the MIT licence.
