# Exam Coach — FEATURES inventory

Feature-by-feature map: what each one does, where it lives in code, the user flow, and current status.

> **Conventions**
> - Code paths are relative to `src/` unless noted.
> - "Local data" = stays in this device's IndexedDB and **never** leaves to the global bank or contribution packs (`notes`, `starred`, `examDate`, `stats`, API keys, GitHub token, `marketplacePasswords`, `subjectGoals`).
> - **Student data** (teacher role: classes, students, exams for students, rubrics, batches, submissions, answers, proposals, grades, feedback) is local to this device and the user's own Hypatia server. It never goes to the Gist sync, the global bank, contribution packs, packages, exam / key-concept / compact exports, nor the study sync with the server. Enforced by `data/studentPrivacy.ts#guardPublicExport` in every export function and by separate server tables; tested in `tests/test_teacher_ts.py` and `tests/test_teacher_generate_api.py`.
> - The app is offline-first. Every feature that isn't explicitly network-bound works without internet.

---

## 1. Subjects, topics and questions (the core)

### 1.1 Subjects
- **What**: Create / rename / recolor / delete a subject. Optional `examDate` (local-only) and `allowsNotes` flag (cheat-sheet allowed at the exam). Cascade-deletes topics, questions, sessions, anchors, key concepts, PDFs.
- **Where**: `domain/models.ts` (`Subject`), `data/repos.ts` (`subjectRepo`), `ui/shell/NewSubject.tsx`, `ui/store/index.ts`.
- **Flow**: "Nueva asignatura" (the + beside the list of subjects) → name and colour → the subject opens.

### 1.2 Topics
- **What**: Ordered list per subject (`order` field). Each topic can link to a single `pdfFilename` (the official PDF in `resources/[slug]/Temas/`).
- **Where**: `domain/models.ts` (`Topic`), `data/repos.ts` (`topicRepo`), `ui/pages/SubjectView.tsx` (Topics tab).
- **Flow**: SubjectView → tab "Temas" → add/rename/reorder.

### 1.3 Questions
- **What**: Four types — `TEST`, `DESARROLLO`, `COMPLETAR`, `PRACTICO`. Markdown + LaTeX in every text field. Optional difficulty 1-5, origin tag (`test` / `examen_anterior` / `clase` / `alumno`), free-form tags, multi-topic via `topicIds`, optional `pdfAnchorId` to jump to a specific PDF page, inline images via `question-images/uuid.ext` references.
- **Where**:
  - Types: `domain/models.ts` (`Question`, `QuestionOption`, `ClozeBlank`, `QuestionStats`).
  - CRUD: `data/repos.ts` (`questionRepo`).
  - Editor: `ui/components/QuestionForm.tsx`.
  - Display: `ui/components/MdContent.tsx` + `utils/renderMd.ts` (marked + marked-katex).
  - Images: `data/questionImageStorage.ts` (save / get / build pack / import).
- **Flow**: SubjectView → Preguntas → "+ Nueva" → QuestionForm → save. The repo computes `contentHash` via `domain/hashing.ts` so duplicates are detected.

### 1.4 Local-only flags on a question
- **What**: `notes` (free-text personal annotation) and `starred` ("difficult — review more"). Both excluded from every export and from `contentHash`.
- **Where**: declared in `Question` (`domain/models.ts`), stripped by `exportGlobalBank` and `exportPackage`, preserved by `gistSync.mergeQuestions`.

---

## 2. Practice sessions

### 2.1 Session modes
- **What**: `random`, `all`, `failed`, `topic`, `smart` (SM-2 priority), `exam` (timed simulation). Multi-subject sessions add `subjectIds` to the session record.
- **Where**: `SessionMode` in `domain/models.ts`, session creation in `SubjectView.tsx` / `GlobalPracticePage.tsx`, scheduler in `domain/spacedRepetition.ts#sortByPriority`.

### 2.2 Session player
- **What**: Renders one question at a time, supports keyboard navigation, computes pass/fail with `domain/scoring.ts` (`scoreTest`, `scoreCompletar`, `scoreAnswer`), shows the `KeyConceptsSidebar` for quick formula lookup, supports exam mode (`?examMode=true&duration=60`).
- **Where**: `ui/pages/PracticeSession.tsx`, `ui/components/KeyConceptsSidebar.tsx`.
- **Flow**: Start session → loop questions → submit → `questionRepo.updateStats()` recalculates SM-2 → `sessionRepo.addAnswer()` → after finish → navigate to Results.

### 2.3 SM-2 spaced repetition
- **What**: Standard SM-2: easeFactor, interval, repetitions, `nextReviewAt` per question; correct/wrong streak adapts the interval. Used by mode `smart` and by `LeitnerBoxes`.
- **Where**: `domain/spacedRepetition.ts` (`calcNextReview`, `sortByPriority`), invoked from `questionRepo.updateStats`.

### 2.3b FSRS-5 scheduler (optional)
- **What**: Ajustes → *Repaso espaciado* switches the scheduler from SM-2 to FSRS-5 and sets the desired retention (0.70-0.97, default 0.90). Each question keeps `fsrsStability` (days until recall drops to 90 %) and `fsrsDifficulty` (1-10); the next review is the day the predicted recall falls to the desired retention. Same-day reviews use the short-term formula. Questions with only SM-2 state start from it (S = interval, D from the ease factor), and `easeFactor`/`repetitions` stay updated, so switching back to SM-2 is safe. The settings card previews the intervals of a new question for each grade.
- **Sync**: `scheduler`, `desiredRetention` and `schedulerSetAt` travel in `syncedSettings` (the choice made last wins as a block, on the device and on the server); the server's `card_review` (chat, MCP, `/api/study/review`) reads them and uses the same maths, and returns `scheduler`, `intervalDays` and, with FSRS, `fsrs.stability/difficulty`. `study_stats` reports the scheduler.
- **Where**: `domain/fsrs.ts` (`fsrsStep`, `fsrsPreview`), `hypatia/fsrs.py` (same maths; `tests/test_fsrs.py` runs both and compares), `ui/components/SchedulerSettings.tsx`.

### 2.3c Page cards (HTML lessons in the schedule)
- **What**: a card that is a whole lesson. It is a DESARROLLO question (so SM-2/FSRS, sync, stats and due counts need nothing new) with `pageHtml` (the sanitized lesson), the title as prompt, its plain text as `modelAnswer` and the tag `pagina`. It is reviewed whole: Flashcard mode shows the lesson (no flip) and four recall buttons (Otra vez / Difícil / Bien / Fácil, keys 1-4) that feed the selected scheduler with the real grade.
- **Create**: Asignatura → *+ Página* (pasted HTML or an imported `.html`, with a sanitized preview); Cuaderno → Estudio → *Guardar como página de repaso* on a study guide, briefing or timeline (Markdown → HTML, citation markers removed, idempotent); the assistant with `page_card_add` (html or markdown); HTTP `POST /api/study/pages`, `POST /api/study/pages/list`, `POST /api/notebook/studio/{id}/to-page`.
- **Review**: `cards_due` lists them with `kind: "page"` and `pageHtml`; `card_review` grades them like any card (the prompt is the page title); `pages_list` (optionally `due_only`) shows the next review of each page. Due counts and `study_stats` include them.
- **Sanitizing** (`hypatia/pages.py` and its twin `src/utils/sanitizeHtml.ts`, same output on the same input): an allow-list tokenizer. Scripts, styles, frames, forms, SVG/MathML, event handlers, inline styles, classes, remote images and non-http(s)/mailto/# links never survive; images are kept only as `data:image/png|jpeg|gif|webp`; links open in a new tab with `noopener`. The lesson is shown inside a sandboxed iframe with a CSP that allows no scripts and only `data:` images, after sanitizing it again.
- **Limits**: CSS from the original page is dropped (basic formatting only: headings, lists, tables, code, quotes, bold/italic); a page may hold up to 1.5 M characters after sanitizing (data images count); PracticeSession and exams treat a page as an ordinary open question (title as the prompt), the whole-page review is Flashcard mode, chat and the MCP tools.
- **Where**: `hypatia/pages.py`, `hypatia/agent_tools.py` (`page_card_add`, `pages_list`), `hypatia/notebook/studio.py` (`to_page`), `src/utils/sanitizeHtml.ts`, `src/data/pageCards.ts`, `ui/components/PageCardView.tsx`, `PageCardForm.tsx`, `ui/pages/Flashcard.tsx`; tests `tests/test_pages.py`, `tests/test_page_cards_ts.py` (Python and TypeScript sanitizers compared).

### 2.3d Lessons from a document (guided lesson + mastery per concept)
- **What**: "teach me this document". A document (pasted text, or a local file Hypatia reads: PDF, DOCX, ODT, EPUB, HTML, TXT) becomes a lesson object: sections, key concepts per section, and one question per concept that lives in the bank (so SM-2/FSRS, sync, stats and due counts need nothing new). Questions are tagged `leccion` and go into a topic named after the lesson, so `weak_topics` and mock exams already see them.
- **Sections** (deterministic, no model): markdown headings, numbered headings (`1.2 Title`), `Tema 3` / `Chapter 2` lines, ALL-CAPS lines, and unmarked short title lines such as a PDF gives (a short capitalised line without final punctuation before a body line); otherwise paragraph blocks of about 2 200 characters. Giants are split, tiny ones folded, at most `max_sections` (default 10, up to 20); up to 60 000 characters per document.
- **Concepts**: per section the same model hook as `questions_suggest` (`hypatia.ai.chat`) returns up to 4 concepts, each with a summary and a TEST or DESARROLLO question; invalid items are dropped. With no model, `use_model=false`, or a reply that is not JSON, deterministic rules take over: definitions (`X es Y`, `X is Y`, `Term: definition`), **bold** terms and the section heading, with a DESARROLLO question whose model answer is the sentence from the document. The result says which was used (`model`, `note`).
- **Flow**: `lesson_get` (without `lesson`: every lesson with its mastery; with it: outline plus the interleaved `flow` of `read` and `question` steps, answers withheld; with `section=n`: the text, concepts and questions of that section). The user answers, `answer_grade` and `card_review` do the rest as for any card.
- **Mastery per concept** (`concept_mastery`, computed on demand, never stored): from the `reviews` table of the questions linked to the concept (for reviews made in the PWA, which only syncs counters, the question's own stats). Accuracy weights each answer by `0.5^(age_days/14)`; mastery = accuracy x min(1, attempts/3). Level: `sin ver` (no attempts), `débil` (accuracy below 0.5, or last answer wrong with accuracy below 0.75), `dominado` (mastery 0.75 or more and last answer right), else `en progreso`. Per lesson: average mastery, level counts and the weakest concepts; per subject: the lessons and the 10 weakest concepts.
- **Tools / HTTP**: `lesson_from_document` (text or path, `save=false` previews with the full text and the drafts, `as_page_card` also adds the lesson as a page card, idempotent per document), `lesson_get`, `concept_mastery`, `lesson_delete` (`delete_questions` optional); `POST /api/study/lessons`, `/lessons/get`, `/lessons/mastery`, `/lessons/delete`.
- **Storage**: SQLite table `lessons` (migration 2, local, not synced to the PWA); the questions themselves are normal synced records.
- **UI** (hoard build only): Cuaderno → *Lecciones* tab (also the *Enséñame un documento* button in a subject's header, which opens it). *Enséñame este documento*: paste text or pick a .txt/.md/.pdf (the PDF text is read in the browser with pdf.js, headings marked), *Vista previa* (nothing stored: sections, concepts and drafted questions) and *Crear lección*; the list of lessons with their mastery; the lesson view with a section stepper, the section text, concept chips with their level, the section's questions (TEST as options, others as free text; *Comprobar* calls /api/study/grade, shows the verdict and the model answer, then four grade buttons with the suggested one highlighted that call /api/study/review) and the *Dominio por concepto* panel (level counts, weakest concepts, a bar per concept that jumps to its section). Keyboard and screen-reader friendly (labels, ria-live results, progress bars with values), touch targets of 44 px, no horizontal scroll at 390 px. Spanish only, like the rest of the app.
- **Limits**: scanned PDFs without a text layer are rejected (use the notebook's OCR path first); unmarked headings are guessed, so a PDF without any structure falls back to paragraph blocks; one question per concept; the lesson is not re-split if the document changes (delete it and create it again).
- **Where**: `hypatia/lessons.py`, `hypatia/backend.py` (`build_lesson_messages`), `hypatia/db.py` (`LESSONS_SCHEMA`), `hypatia/agent_tools.py`, `hypatia/api/study.py`, `src/data/lessonsClient.ts`, `src/ui/components/notebook/LessonsPanel.tsx` (tab in `src/ui/pages/Notebook.tsx`, button in `SubjectView.tsx`); tests `tests/test_lessons.py`.
### 2.3e Oral cards (spoken question, spoken answer)
- **What**: *Repaso oral* asks the due cards aloud and takes the answer by voice. The server transcribes the recording, the family's language model compares it by meaning with the expected answer (covered / missing / feedback), the feedback is spoken, and the grade enters SM-2/FSRS through the same `review` as `card_review` (`via: "oral"` in the review history). One card after another with no mouse: the microphone closes on silence, Espacio/R/S/Esc and the spoken commands «repite la pregunta», «siguiente», «parar» drive the session.
- **Family services**: voice from Prospero's Hoard (`voice_tts`), transcription from Funes's Hoard (`transcribe_file`) or Prospero's Hoard (`voice_transcribe`) or a local `faster_whisper`; all through the hub.
- **Without a microphone or a model**: *Subir audio* and a typed answer use the same comparison; without a model, test and fill-in cards are graded by rule and open cards are self-graded with the expected answer on screen.
- **Where**: `hypatia/oral.py`, `hypatia/api/study.py` (`/api/study/oral/*`), `hypatia/agent_tools.py` (`oral_card_next`, `oral_card_answer`, `oral_speak`), `src/data/oralClient.ts`, `ui/pages/OralReview.tsx` (routes `/oral`, `/oral/:subjectId`); tests `tests/test_oral.py`.

### 2.3f Objection rehearsal of a Cicero deck
- **What**: `rehearsal_prepare` reads a Cicero deck through the Hub (`deck_get` full) and makes a subject «Ensayo · <deck>» with one topic per slide and one DESARROLLO question per objection: prompt = the objection, `modelAnswer` = what the slide must support, `keywords`, the verbatim evidence in `explanation` and `sourceRef` = `hoard://cicero/deck/<deck>/slide/<slide>`. Objections are passed by the agent or drafted by the model from the slides and the text of their cited sources (`source_get`); a drafted quote that is not in the sources is dropped.
- **Check**: `rehearsal_check` judges each slide's text and speaker notes against its objections (model verdict holds / weak / fails; keywords without a model) and sends weak and failing slides to Cicero's `deck_defects_receive` with origin `hypatia:rehearsal/<subject>`. That list is the whole verdict, so a fixed slide is closed in Cicero by the next check. An objection that could not be judged (no model answered and it has no keywords) is `unjudged`: it goes in `pending`, its open defect stays open in Cicero, and the check does not say the slides hold.
- **Undo**: `rehearsal_undo` takes back the last check (and sends Cicero the previous verdict, with `reopen` naming the defects that check closed, so an objection that was pending before it is open again as it was) or, with no check left, the questions, topics and subject the rehearsal created.
- **Where**: `hypatia/rehearsal.py`, `hypatia/agent_tools.py`; state in kv `rehearsal:<subject id>`; tests `tests/test_rehearsal.py`.

### 2.4 Auto-scoring
- **What**:
  - TEST: set-equality on `correctOptionIds`.
  - COMPLETAR: per-blank, normalized text vs `accepted[]`.
  - DESARROLLO / PRACTICO: returns `null` → manual correction in Results page.
- **Where**: `domain/scoring.ts`.

### 2.5 Manual correction
- **What**: For DESARROLLO answers, Results page exposes a "correct / wrong" toggle that sets `UserAnswer.manualResult`. `keywordMatchCount` highlights how many `keywords` appeared in the free-text answer.
- **Where**: `domain/scoring.ts#keywordMatchCount`, `ui/pages/Results.tsx`.

### 2.6 Resume incomplete sessions
- **What**: Sessions without `finishedAt` show up in Hoy (`ui/pages/Home.tsx`), with resume and discard. Practice page resumes at the first unanswered question.
- **Where**: `ui/pages/Home.tsx`, resume logic in `PracticeSession.tsx`.

### 2.7 Study streak
- **What**: `studyStreak` and `lastStudyDate` updated when a session finishes (`sessionRepo.finish`). Reset to 1 if more than one day gap.
- **Where**: `data/repos.ts#sessionRepo.finish`, displayed on Hoy and `GlobalStats.tsx`.

---

## 3. Exams (curated sets)

- **What**: An `Exam` is an ordered subset of question IDs for a subject — used to build mock exams or curated flashcard decks.
- **Where**: type in `domain/models.ts` (`Exam`), repo `data/repos.ts#examRepo`, UI `ui/components/ExamsTab.tsx`.
- **Export / import**: `data/exportImport.ts` (`exportExams`, `importExams`) — bundles exams + their referenced questions in an `ExamExport`. On import, questions are matched by `contentHash` against the local bank; missing ones are skipped with a warning.

---

## 4. Key concepts (formulas / definitions / remarks)

- **What**: Per-subject reference cards. Three categories: `formula`, `definition`, `remark`. Markdown + LaTeX content, optional topic link, `order` per category.
- **Where**: type `domain/models.ts#KeyConcept`, repo `data/repos.ts#keyConceptRepo`, tabs `ui/components/KeyConceptsTab.tsx`, in-session lookup `ui/components/KeyConceptsSidebar.tsx`.
- **Export / import**: `data/keyConceptsImport.ts` produces a `KeyConceptsPack` JSON, deduped on import by SHA-256 of `category + title + content`.
- **PDF export**: `utils/pdfExport.ts#generateKeyConceptsPDF` (jsPDF + html2canvas, KaTeX-aware).

---

## 5. Flashcard mode

- **What**: A flip-card practice surface. URL params control filter and count. Does NOT touch `stats`.
- **Where**: `ui/pages/Flashcard.tsx`. Re-renders `clozeText` with the first accepted answer highlighted.
- **Flow**: SubjectView → "Flashcards" → opens `/flashcard/:subjectId?topic=&types=&mode=&count=`.

---

## 6. Read mode

- **What**: A vertical read-only view of every question for a topic, expand for answers, keyboard nav (j/k/arrows, l to expand).
- **Where**: `ui/pages/ReadMode.tsx`.

---

## 7. Listen mode (PDF → TTS)

This is the most engineering-heavy feature.

### 7.1 Two TTS engines
- **`ttsEngine.ts`** 🔊 — wraps `window.speechSynthesis`. Picks the best Spanish voice (Google / MS neural priority). Adds background-resume polling to defeat Chrome Android suspending speechSynthesis.
- **`audioTtsEngine.ts`** 🔊 — pre-synthesizes every block with **Piper VITS** in the browser, concatenates them into a single WAV, plays it through one `<audio>` element. This is the only way to keep playing in the background on aggressive Android 16 builds.

### 7.2 Piper neural TTS
- **What**: `@mintplex-labs/piper-tts-web` runs ONNX in WASM. Six Spanish voices (Carl x-low / Dave / Sharvard / Ald / Claude / mls_10246). First use downloads ~27–90 MB; cached in IndexedDB by `piperTts.ts` (Brave-OPFS-safe).
- **Where**: `utils/piperTts.ts`.

### 7.3 PDF text extraction for TTS
- **What**: Uses `pdfjs-dist` to read fonts, sizes, columns; classifies blocks into `paragraph / heading / math / list / table / callout`; strips headers/footers; merges paragraphs across lines.
- **Where**: `utils/pdfTextExtractor.ts`.

### 7.4 Math-to-speech
- **What**: Converts Unicode math (α, ∫, ∇, ≈, ⊆, …) and KaTeX-ish patterns into Spanish text before TTS.
- **Where**: `utils/mathSymbolSpeech.ts`.

### 7.5 Background-survival audio
- **What**:
  - Real-WAV keep-alive `<audio>` (150 Hz at -70 dBFS) in DOM loop so Android doesn't kill the tab.
  - AudioContext oscillator as backup.
  - Screen Wake Lock.
- **Where**: `utils/audioKeepalive.ts`.

### 7.6 Media Session API
- **What**: Lock-screen / notification controls with title (PDF or topic) and play/pause/next/prev/stop/seek.
- **Where**: `utils/mediaSessionController.ts`.

### 7.7 Background WAV pre-synthesis
- **What**: Singleton manager `BackgroundSynthesisManager` that keeps generating block WAVs even after the user navigates away from `PdfListenMode`. Reports progress to the Zustand store (`synthesisJobs`). Cached in IndexedDB DB `audio-tts-wav-cache`.
- **Where**: `utils/backgroundSynthesis.ts`. Wired in `main.tsx` via `setProgressUpdater`.

### 7.8 UI
- **Where**: `ui/pages/PdfListenMode.tsx` and `ui/components/TtsControls.tsx`. Two URL shapes:
  - `/subject/:subjectId/listen/:topicId` — topic PDF.
  - `/subject/:subjectId/listen-resource?file=Resumenes/foo.pdf` — any other resource.

---

## 8. PDF support

### 8.1 Viewer
- **Where**: `ui/components/PdfViewer.tsx` — pdfjs-dist viewer with `goToPage(n)` exposed via `forwardRef` so question buttons "Abrir en página X" can jump there.

### 8.2 PDF storage (three-tier)
1. **File System Access API** (Chrome / Edge 86+) — picks a real folder on disk. Handle is stored in Dexie table `fsaHandles`. Files: `[chosen folder]/[subjectId]/[filename].pdf`.
2. **OPFS** (`navigator.storage.getDirectory()`) — Android Chrome / iOS Safari 15.2+. No picker, no quota dialog.
3. **IndexedDB** (`pdfResources` table) — universal fallback.
- **Where**: `data/fsaStorage.ts`, `data/pdfStorage.ts`. Quota check `checkStorageQuota`. One-shot migration `migrateAllPdfsToFolder`.

### 8.3 Dev-server PDF upload
- **What**: When `npm run dev` is running, `POST /api/upload-pdf` writes the PDF into `resources/[slug]/Temas/` and updates `index.json`. Lets the maintainer commit PDFs to git.
- **Where**: `data/pdfStorage.ts#savePdfToServer`.

### 8.4 PDF tools page
- **What**: 100 % client-side using `pdf-lib`. Merge, split (by ranges / size / every-N), extract pages, rotate (90/180/270), images→PDF, watermark, read/edit metadata.
- **Where**: `services/pdfTools/*` + `ui/pages/PdfToolsPage.tsx`.

### 8.5 PDF export of questions / concepts / exams
- **What**: Renders Markdown + KaTeX into HTML, screenshots with html2canvas, drops into jsPDF page-by-page.
- **Where**: `utils/pdfExport.ts` (`generateQuestionsPDF`, `generateKeyConceptsPDF`, `generateExamsPDF`). Selector modal: `ui/components/PdfExportModal.tsx`.

---

## 9. AI question extraction / generation

### 9.1 Providers
- **`OpenAIProvider`** — `gpt-4o`, `gpt-4o-mini`, `gpt-4.1`, `gpt-4.1-mini`. Direct fetch to `api.openai.com`.
- **`AnthropicProvider`** — `claude-sonnet-4-5`, `claude-haiku-4-5`, `claude-opus-4-5`. Uses `anthropic-dangerous-direct-browser-access` header.
- **`WebLLMProvider`** — Local Llama 3.1 / 3.2 via WebGPU. First load downloads ~4 GB model. Singleton engine cache.
- **Where**: `services/providers/openaiProvider.ts`, `anthropicProvider.ts`, `webllmProvider.ts`. Selected by `services/aiEngine.ts#getActiveProvider`.

### 9.2 Modes
- `generate` — produce N new questions from any uploaded text.
- `extract` — pull questions that already exist in the document.

### 9.3 File ingestion
- **What**: PDF (via `pdfTextExtractor`), DOCX (via `mammoth`), TXT / MD, and images (sent to vision API as base64).
- **Where**: `services/aiEngine.ts#extractFileContent`.

### 9.4 Subject-aware prompts
- **What**: Builds a slim "Anexo de topicKeys exactos" tailored to the current subject so the model uses real slugs.
- **Where**: `services/generateSubjectGuide.ts`. Optionally a full guide from `data/generateContributionGuide.ts`.

### 9.5 Review modal
- **What**: Accept / reject / edit each extracted question, override topic, then bulk-create through `questionRepo.create`.
- **Where**: `ui/components/AIReviewModal.tsx`. Triggered by `ui/components/AIExtractionTab.tsx`.

### 9.6 Single-question explanation generator
- **What**: For any TEST question, generates a short Spanish explanation via the active provider.
- **Where**: `services/aiEngine.ts#generateExplanation`, called from `ui/components/QuestionPreview.tsx`.

---

## 10. Continuous evaluation (grades & deliverables)

### 10.1 Deliverables tracker
- **What**: Activities (graded 0–10), tests (binary completion), exams (the final exam), and "otro". Each has a status cycle `pending → in_progress → done → submitted`, a due date / time, and a `continuousPoints` weight.
- **Where**: type `domain/models.ts#Deliverable`, repo `data/deliverableRepo.ts`, UI `ui/pages/Deliverables.tsx`. Calendar feed `ui/components/CalendarWidget.tsx`.

### 10.2 Grading config
- **What**: Per-subject `SubjectGradingConfig` (continuous weight, cap, default test points, exam grade).
- **Where**: `domain/models.ts#SubjectGradingConfig`, repo `data/deliverableRepo.ts#gradingConfigRepo`. Defaults in `domain/grading.ts#DEFAULT_GRADING_CONFIG`.

### 10.3 Grade math
- **What**: `calcContinuousRaw`, `calcGradeBreakdown` (raw, capped, contribution, exam contribution, final, remaining potential, best case).
- **Where**: `domain/grading.ts`. Worked-example in the file header.

---

## 11. Marketplace (subject packages)

### 11.1 Package format
- A `.examcoach.zip` containing:
  - `manifest.json` (`PackageManifest`)
  - `bank.json` (`SubjectBank`: topics, questions, keyConcepts, exams, pdfAnchors)
  - `Temas/`, `Examenes/`, `Resumenes/`, `Practica/` folders with PDFs and other resources
- Paid / private packs are AES-256-GCM encrypted into `.examcoach.enc` (PBKDF2-SHA256, 100 k iterations).

### 11.2 Registry (GitHub Releases)
- **What**: `packageRegistry.ts` lists releases of `Mlgpigeon/SubjectPacks`. Manifest is read from a ```json``` code block in the release body. Downloads go through a Cloudflare Worker proxy (`https://examcoach-proxy.examcoach.workers.dev`) for CORS.
- **Where**: `data/packageRegistry.ts`. 5-minute localStorage cache (`examcoach-registry-cache`). Stale cache returned on rate-limit / offline.

### 11.3 Install / uninstall / export
- **Where**: `data/packageManager.ts` (`installPackage`, `uninstallPackage`, `exportPackage`).
- Deduplicates topics by slug, questions by `contentHash`, key concepts by `contentHash`, exams by name. Existing local subject (same slug) is reused; otherwise a new one is created with a picked color.
- Resources are imported into `pdfResources` with category prefixes (`Examenes/`, `Resumenes/…`).

### 11.4 Encryption
- **Where**: `data/packageCrypto.ts` (AES-256-GCM). UI prompts for password; stored per-pack in `settings.marketplacePasswords` so re-decryption is silent.

### 11.5 Orphan migration & repair
- **What**: `migrateOrphanSubjects` — for old subjects imported before the marketplace existed, build a synthetic `InstalledPackage` so they show up as "installed". `repairOrphanRecords` — find deliverables / sessions / grading configs / topics / questions that point to a now-deleted subject and reassign them by slug or by `contentHash` matching.
- **Where**: `data/packageManager.ts`. Triggered from `ui/shell/Shell.tsx` on mount.

### 11.6 UI
- **Where**: `ui/pages/Marketplace.tsx`. Search, install progress, update detection (`checkForUpdates` via semver compare).

---

## 12. Global bank (bundled seed)

- **What**: `src/data/global-bank.json` ships with the app. On first load (or forced from Settings), `syncWithGlobalBank` merges into IndexedDB. Identity is by `slugify(name)` for subjects, composite slug for topics, and `contentHash` for questions / key concepts. `examDate` is never written; `stats` start at 0.
- **Where**: `data/globalBank.ts`. Triggered from `useStore.syncGlobalBank` on first run. Validated by Zod (`BankExportSchema`).

---

## 13. Contribution packs (community-authored questions)

### 13.1 Format
- `ContributionPack` — version 1, kind "contribution". Each question has `subjectKey`, `topicKey`, optional `topicKeys[]` for multi-topic, optional `pdfAnchor`, optional inline images.

### 13.2 Authoring guide
- **What**: `generateContributionGuide.ts` produces a personalized `GUIA_CONTRIBUTION_PACKS.md` from the user's actual subjects/topics so ChatGPT prompts get exact slugs.
- **Where**: `data/generateContributionGuide.ts`.

### 13.3 Preview / import / undo
- **What**: `previewContributionPack` shows per-subject/topic new-vs-duplicate counts. `importContributionPack` dedups by `contentHash`, can map unmatched topics manually (`TopicMappings`), guards against re-entry. `undoContributionImport` deletes everything that came from a given `sourcePackId` and removes the entry from `importHistory`.
- **Where**: `data/contributionImport.ts`. UI: `ui/pages/Settings.tsx`.

### 13.4 Export
- **Where**: `exportContributionPack` (whole subject or topic) and `exportContributionPackByIds` (selective). Inline-image map is built from any `question-images/` reference in the prompts.

### 13.5 Commit & clean (maintainer)
- **What**: `commitAndCleanContributions` writes the current global bank to `src/data/global-bank.json` via `POST /api/write-global-bank` (dev server only), then clears `sourcePackId` from all questions / key concepts so they become part of the bank.
- **Where**: `data/exportImport.ts`. Used from the window menu.

### 13.6 Remove duplicates
- **What**: Re-hash every question with the current algorithm, group by hash, keep the most-seen + most-recent, delete the rest, and prune broken refs from sessions.
- **Where**: `data/exportImport.ts#removeDuplicateQuestions`. Used from the window menu.

---

## 14. Resources (PDFs / DOCX / notebooks per subject)

- **What**: Each subject can have `Temas/`, `Examenes/`, `Resumenes/[autor]/`, `Practica/[actividad]/` of any document type.
- **Static path**: `public/resources/[slug]/...` shipped with the build (`data/resourceLoader.ts` resolves URLs via `import.meta.env.BASE_URL`).
- **DB path**: imported via ZIP using `data/resourceImporter.ts`; listed with `data/resourceFromDB.ts`. Combines both sources via `data/pdfStorage.ts#listStoredPdfs`.
- **Mapping**: A `Temas/index.json` describes `{ topicTitle, pdf }[]`; on import we try to auto-link PDFs to topics by title.

---

## 15. Sync across devices (GitHub Gist)

- **What**: Push the entire DB (subjects / topics / questions / sessions / pdfAnchors / keyConcepts / exams / deliverables / gradingConfigs / settings / inline images / installedPackages + a PDF manifest) into a private Gist. Pull merges in with the same dedup keys as the global bank. PDFs go as base64 files; large PDFs are split into 10-page parts with `pdf-lib`.
- **Where**: `data/gistSync.ts`. Auto-sync every 5 min + on `visibilitychange=hidden`. Wired in `main.tsx` via `startAutoSync`.
- **Not synced**: API keys, GitHub token itself, `fsaHandles`, the Piper WAV cache.

---

## 16. Anki interop

- **Export**: `utils/ankiExport.ts#exportToAnkiTsv` — Anki-compatible TSV `Front\tBack\tTags`.
- **Import**: `utils/ankiImport.ts#parseAnkiTsv` — creates DESARROLLO questions from Anki cards.

---

## 17. Stats and visualizations

- **Per-subject** (`Stats.tsx`): `LeitnerBoxes` (5 buckets from SM-2 fields), mastery by topic, recent sessions, study-guide download.
- **Per-subject study guide**: `data/exportStudyGuide.ts#generateStudyGuide` — Markdown of weak (<70 %) or starred questions, with model answers/options and personal notes.
- **Global** (`GlobalStats.tsx`): performance curve, streak, 70 %-target reference line.
- **Search**: `ui/pages/Search.tsx` (`/`, or the field of the window bar), over every question, passage and guide of every subject.

---

## 18. Theme & PWA

- **Theme**: `ui/context/ThemeContext.tsx` toggles `data-theme="light"|"dark"` on `<html>` and persists in `localStorage` (`ec-theme`). Matched by `index.css` CSS variables.
- **PWA**: `vite-plugin-pwa` `autoUpdate`. `PwaUpdateBanner` reloads on controller-change. `PwaInstallBanner` listens for `beforeinstallprompt` and includes an iOS hint. `StorageWarningBanner` polls quota every 5 min.

---

## 19. Settings & utilities

- **Where**: `ui/pages/Settings.tsx`. Exposes:
  - Alias (for contribution `createdBy`).
  - AI settings modal (`AISettingsPanel`).
  - GitHub token + Gist sync (push / pull / "fetch raw URL").
  - PDF folder setup (FSA picker or OPFS toggle) + one-click migrate.
  - Bank export (`exportBank` / `exportGlobalBank`), exam export/import, contribution preview/import/undo, compact export, image dev-server sync.
  - Import history display.

---

## 20. Teacher role (Profesor)

Role switch: `ui/components/RoleSwitch.tsx` (foot of the side list, Ajustes → Rol; on phones above the subjects), stored per device in `localStorage` by `data/role.ts`. Teacher mode adds screens; nothing of the student mode is hidden. Routes `/teacher` (tabs), `/teacher/exam/:examId`, `/teacher/batch/:batchId` (`ui/pages/teacher/*`).

### 20.1 Classes
- **What**: groups (`TeacherClass`: name, course, year, subjectIds) and students (`TeacherStudent`: displayName, optional email, order). Roster import from pasted text or CSV with header (`nombre`, `apellidos`, `email/correo`, `alias`) or `Apellidos, Nombre` lines; duplicates skipped.
- **Where**: `domain/teacher.ts`, `domain/teacherCore.ts#parseRoster`, `data/teacherRepo.ts` (`classRepo`, `studentRepo`), `ui/pages/teacher/ClassesTab.tsx`.

### 20.2 Exam generation
- **What**: subject, topics, counts per type, points per type, difficulty mix (bank difficulty 1-2 / 3 / 4-5), versions A–D, header, test penalty. Source `bank`, `generate` (local model from the notebook's indexed sources) or `mixed` (bank first). Model drafts cite passages (file, page/heading, snippet) — drafts without a valid citation are dropped — and need approval (`reviewDrafts`): approved questions enter the bank with a «Fuente: …» line and the `profesor` tag. Versions keep content and shuffle question and option order with a seeded PRNG identical in TS and Python. Answer key per version. The exam is mirrored as an `Exam` (practice / flashcards).
- **Where**: `data/teacherExams.ts`, `domain/teacherCore.ts#buildVersions/answerKey`, server `hypatia/teacher/generate.py` (job `exam_generate`), UI `TeacherExamsTab.tsx`, `TeacherExamPage.tsx`. PDF: `utils/teacherPdf.ts#generateTeacherExamPDF` (versions, keys, rubrics; KaTeX via `pdfExport.ts`).

### 20.3 Rubrics and grade scale
- **What**: criteria with weight and levels (descriptor + points), per question or exam-wide. Score: each criterion is worth weight/Σweights of the question × level points / best level points. «Proponer rúbrica» via the server (`/api/teacher/rubrics/propose`, deterministic template without a model). Scale 0–10, one decimal, Suspenso / Aprobado / Notable / Sobresaliente, configurable (`teacherSettings`).
- **Where**: `ui/pages/teacher/RubricEditor.tsx`, `RubricsTab.tsx`, `domain/teacherCore.ts#rubricBreakdown/gradeFromPoints/bandOf`, `hypatia/teacher/rubrics.py`.

### 20.4 Batch correction (Entregas)
- **What**: batch = exam + class, one submission per student (versions alternate by roster order). Grid of printed positions per version (letters for TEST, `x; y` for COMPLETAR) or CSV paste; open answers by text, PDF text (`utils/pdfTextExtractor.ts`) or photo transcription (vision model through the server, otherwise typed). TEST/COMPLETAR scored like `domain/scoring.ts` (letters mapped through the version's option order; optional penalty). «Corregir con IA» = server job `grading_run`: per criterion level, points, justification, literal quotes (verified as substrings, others dropped), confidence; stored as `gradingProposals`. Review side by side, accept or override (points or rubric levels), confirm → grade, band, feedback (strengths, mistakes, topics + key concepts to review). Grades CSV (`;`, decimal comma) and feedback PDF.
- **Where**: `data/teacherBatch.ts`, `ui/pages/teacher/GradingBatchPage.tsx`, `hypatia/teacher/assess.py`.

### 20.5 Class analysis and reinforcement
- **What**: success per question/topic, wrong options, common wrong blanks, weak criteria, grade bands and histogram, mean/median/pass rate; topics combined across a class's exams. «Reforzar» builds an `Exam` from bank questions of topics under 60 % for the class or one student (named without the student).
- **Where**: `domain/teacherCore.ts#analyze/combineTopics`, `data/teacherBatch.ts#createReinforcement`, `ui/pages/teacher/AnalysisTab.tsx`, `hypatia/teacher/analysis.py`.

### 20.6 Sync and server
- **What**: Dexie v9 tables ↔ server `teacher_records` via `/api/teacher/sync/{state,pull,push}` (last write wins by `updatedAt`, deletion rows), started by `hoardSync.startHoardSync` (hoard mode only). Model work runs as jobs on the notebook worker thread (`teacher_jobs`; statuses `done`, `no_model`, `no_sources`, `error`). 18 MCP tools in `hypatia/teacher/tools.py`.
- **Where**: `data/teacherSync.ts`, `data/teacherSyncCore.ts`, `data/teacherClient.ts`, `hypatia/teacher/store.py`, `jobs.py`, `api/teacher.py`.

### 20.7 In the family (agenda, job events, card origin)
- **What**: `GET /api/family/agenda` (exam dates, teacher-exam dates, pending deliverables, "N tarjetas para repasar hoy"; manifest `x-family.agenda`); teacher jobs post `hypatia.job.queued|started|progress|done|failed|cancelled` (kind `teacher`) instead of `hypatia.teacher_job.*`; `cards_add` stores `source_ref` as `sourceRef` (shown as an *Origen* chip in `QuestionForm.tsx`).
- **Where**: `hypatia/agenda.py`, `hypatia/familyevents.py`, `hypatia/teacher/jobs.py`, `hypatia/bank.py#add_question`, `hypatia/agent_tools.py#run_cards_add`, `tests/test_family.py`.

---

## Feature → file quick index

| Feature | Primary file |
|---|---|
| Questions CRUD | `data/repos.ts#questionRepo` |
| Auto-score | `domain/scoring.ts` |
| SM-2 | `domain/spacedRepetition.ts` |
| Page cards (HTML lessons) | `hypatia/pages.py`, `utils/sanitizeHtml.ts`, `data/pageCards.ts` |
| Lessons from a document, mastery per concept | `hypatia/lessons.py`, `ui/components/notebook/LessonsPanel.tsx` |
| Continuous grade | `domain/grading.ts` |
| Content hashing | `domain/hashing.ts` |
| Slug / normalize | `domain/normalize.ts` |
| Persistence | `data/db.ts` |
| Big-PDF storage | `data/fsaStorage.ts` + `data/pdfStorage.ts` |
| Cross-device sync | `data/gistSync.ts` |
| Global bank | `data/globalBank.ts` |
| Contribution packs | `data/contributionImport.ts` |
| Marketplace | `data/packageManager.ts` + `data/packageRegistry.ts` |
| AES encrypt | `data/packageCrypto.ts` |
| Inline images | `data/questionImageStorage.ts` |
| AI orchestration | `services/aiEngine.ts` |
| TTS player | `utils/audioTtsEngine.ts` / `utils/ttsEngine.ts` |
| Piper voices | `utils/piperTts.ts` |
| Background TTS jobs | `utils/backgroundSynthesis.ts` |
| Markdown + LaTeX | `utils/renderMd.ts` |
| PDF tools | `services/pdfTools/*` |
| PDF export | `utils/pdfExport.ts` |
| State store | `ui/store/index.ts` |
| Routing | `ui/routes.tsx` |
| Bootstrap | `src/main.tsx` |
| Teacher core (scale, versions, scoring, analysis) | `domain/teacherCore.ts` |
| Teacher storage / sync | `data/teacherRepo.ts` + `data/teacherSync.ts` |
| Student-data export guard | `data/studentPrivacy.ts` |

