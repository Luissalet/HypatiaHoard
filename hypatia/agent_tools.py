"""Tools exposed to the assistant. One list drives /api/agent/* and mcp_server.py:
the study tools defined here, the notebook tools (hypatia.notebook, optional) and
two Hypatia-compatibility aliases used by Faustus's `hoard-study-cards` skill."""

from __future__ import annotations

from typing import Any, Literal, Union
from datetime import date

from pydantic import BaseModel, Field

from . import __version__, bank, grading, lessons, oral, origins, pages, plan, records, study, suggest, study_calendar
from .family_materials import source_markdown
from .hoard_link import fam_materials as fm
from .math_tool import compute as compute_math
from .math_tool import continued_fraction, congruence_system, convert_base, descriptive_statistics, integer_pair, interpolate, linear_congruence, linear_system, matrix_calculate, partial_fractions, polynomial_division, polynomial_gcd, rational_taylor, values as math_values
from .services import Services
from .tooling import Tool, ann

from .study_tools import FAMILY_STUDY_TOOLS
from .teacher.tools import TEACHER_TOOLS

try:  # Agent B's notebook package; the study tools work without it.
    from .notebook import NOTEBOOK_TOOLS
    from .notebook.sources import subject_of_sources
except ImportError:  # pragma: no cover - depends on the checkout
    NOTEBOOK_TOOLS = []

AGENT_INSTRUCTIONS = """Hypatia's Hoard is the user's exam-prep bank (the same data as the Exam Coach PWA at http://127.0.0.1:5187, synced both ways): subjects, topics, questions (TEST, DESARROLLO, COMPLETAR, PRACTICO) with spaced repetition, key concepts, deliverables, and a notebook of the user's own sources (PDFs, notes) with citations.
Quizzing: call cards_due (or exam_mock for a mock exam), show ONLY the prompt (and the options for TEST), wait for the user's real answer, then grade it: answer_grade for TEST/COMPLETAR (deterministic) or DESARROLLO/PRACTICO (model rubric; if it returns no verdict, compare with modelAnswer yourself), then call card_review once with the prompt you showed (and the id) and the grade the answer earns: again if wrong, blank, "no me acuerdo" or about something else; hard if partly right; good if right; easy only if instant and complete. Then say what the model answer said.
Page cards (kind \"page\" in cards_due: an HTML lesson, `pageHtml`) are reviewed whole: show the lesson (or its text), ask how much the user recalls, and call card_review with the prompt (the page title) and the grade they report; there is no answer to withhold. Create them with page_card_add from material the user has.
Oral review (the user answers by voice): oral_card_next gives the next due card with its question already spoken (audio.path); play or read it, get the user's recorded answer (audio_path) or what they said (transcript), and call oral_card_answer once: it transcribes, compares by meaning, records the grade and returns what was right (covered), what was missing, the spoken feedback and the next card. Pass the ids already asked in `exclude`. Do not also call card_review for that answer.
When the user wants to review a transcript, use oral_card_answer with record=false for each preview. Show the literal evidence, flag repeated passages and wait for confirmation. Save once with the card id, latest transcript, selected grade and confirm_preview set to the previewToken from that answer.
Teach a document: lesson_from_document turns pasted text or a file (PDF, DOCX...) into a lesson (sections, key concepts, one question per concept stored in the bank; save=false previews). Then lesson_get(lesson, section=n) gives one section to teach and its questions to interleave; quiz them as usual (answer_grade, card_review). concept_mastery shows the mastery per concept computed from the review history; use it to pick what to reteach.
Never reveal the answer before the user has answered. Never call card_review without a real answer from the user in this conversation. Never invent questions, grades or sources.
Adding questions: only from material the user has (their notes, a notebook source, what they said). Prefer questions_suggest (shows drafts; nothing saved) and save only what the user accepts with questions_suggest_accept. If a tool returns `material` and a `note` instead of drafts/answers, no local model was available: do the work yourself from that material.
Notebook: cite passages with [n] exactly as the tools number them, never cite a source you were not given, and prefer notebook_search (cheap, passages with citations) when you can compose the answer yourself; use notebook_ask/studio_generate when the user wants the app to generate it.
For exact arithmetic, polynomial expansion/factorization, polynomial equations, derivatives, integrals or limits, use math_compute and report its result. expand and factor work on polynomials with rational coefficients in one variable; factor works over the rationals, so x**2-2 remains unchanged. Constant denominators are allowed; variable denominators and negative variable powers are not polynomials. Integration takes both lower/upper strings or neither (a primitive with arbitrary constant C). Limits require point; side defaults to both and compares the two sides. oo/-oo are infinite endpoints. Report divergent, nonexistent and unevaluated outcomes as such, never as numerical answers. For systems of linear equations use math_linear_system, with number strings and variables in column order. For value tables use math_values with ordered finite real constant points; report undefined/invalid/complex rows explicitly. Point evaluation preserves the original arithmetic tree and is not a limit. For polynomial interpolation from rational point pairs use math_interpolate; preserve the number strings and report the exact polynomial, degree and residual check. This is interpolation, not regression or prediction. For integer base conversion use math_base_convert with the original number string and explicit source/target bases2–36. Results are signed integers, not fixed-width words or two's complement. For exact rational matrix determinants, inverses or reduced row echelon forms use math_matrix. Singular matrices have no inverse; pivot columns are counted from1. Inverse residuals check A*inverse-I, not a step-by-step proof. These calculators are independent of the study bank.
Teacher role (classes, exams for students, rubrics, batch correction): exam_generate builds an exam from the bank and/or drafts questions from the teacher's sources with citations (drafts need exam_drafts_review); grading_run only PROPOSES grades for open answers against the rubric: show grading_review to the teacher and call grading_confirm only with what the teacher accepts. Student names, answers and grades stay on this PC: never send them anywhere else.
For integer gcd/lcm and Bezout identities use math_integer_pair with two signed decimal integer strings. Report its exact coefficients and identity check; coefficients are not unique. Euclidean divisions use absolute values. Two zeros use gcd/lcm and coefficients zero by convention; either zero makes lcm zero. This does not factor primes or change the study bank.
For a*x = b modulo a nonzero integer use math_linear_congruence with signed decimal strings a,b,modulus. Negative modulus is normalized to its absolute value. Report no_solution when gcd does not divide b; otherwise report the complete integer family x=residue+k*period, k any integer, and residue_count distinct residues modulo |modulus|. Period1 means all integers. This tool solves one equation without enumeration.
For simultaneous x=residue modulo modulus conditions use math_congruence_system with a list of exact residue/modulus strings. Noncoprime moduli are supported. Report the complete family or the incompatible condition and gcd check. Period1 means all integers; no study bank is read or changed.
For finite continued fractions use math_continued_fraction with an exact integer, finite decimal or integer-fraction string. Report the coefficients and convergents as strings; the final convergent reconstructs the normalized input exactly. Negative inputs use floor quotients. This does not expand pi, radicals or periodic irrationals, or prove optimal approximation. No study bank is read or changed.
For polynomial quotient and remainder use math_polynomial_division with two polynomials in x, y or t over the rationals. Report the exact quotient, remainder and A=B*Q+R verification. Remainder is zero or has degree below the divisor. This is not multivariate or rational-function division, and does not provide long-division steps or change the study bank.
Never read the data folder or the database directly; use these tools only."""

QType = Literal["TEST", "DESARROLLO", "COMPLETAR", "PRACTICO"]
Grade = Union[int, str]


class Empty(BaseModel):
    pass


class RecordRef(BaseModel):
    kind: Literal["subject", "topic", "question", "session", "pdfAnchor", "keyConcept", "exam",
                  "deliverable", "gradingConfig", "installedPackage", "class", "student", "teacherExam",
                  "rubric", "gradingBatch", "submission", "proposal", "teacherSettings"]
    id: str = Field(..., min_length=1, description="Exact existing server record id; not a name or a new-object route.")


class RecordPatchArgs(RecordRef):
    patch: dict[str, Any] = Field(..., description="Only changed top-level fields; null removes a field. Arrays and objects replace their field. Omit untouched fields, including stats. Do not supply id, createdAt, updatedAt or contentHash.")
    merge_objects: bool = Field(False, description="Recursively merge changed object fields instead of replacing whole objects (e.g. teacher exam header). Arrays still replace their field.")


def run_record_get(services: Services, args: RecordRef) -> dict:
    return {"kind": args.kind, "record": records.get_record(services, args.kind, args.id)}


def run_record_patch(services: Services, args: RecordPatchArgs) -> dict:
    return {"kind": args.kind, "record": records.patch_record(services, args.kind, args.id, args.patch, args.merge_objects)}


class MathComputeArgs(BaseModel):
    operation: Literal["evaluate", "expand", "factor", "solve", "differentiate", "integrate", "limit"]
    expression: str = Field(..., min_length=1, max_length=200, description="Arithmetic expression or equation; use ** for powers, e.g. x**2-2=0.")
    variable: Literal["x", "y", "t"] = "x"
    lower: str | None = Field(None, min_length=1, max_length=200, description="Integration lower bound; provide upper too. Real constant expression or -oo/oo. Omit both for a primitive.")
    upper: str | None = Field(None, min_length=1, max_length=200, description="Integration upper bound; real constant expression or -oo/oo.")
    point: str | None = Field(None, min_length=1, max_length=200, description="Required for limit: real constant expression or -oo/oo.")
    side: Literal["both", "left", "right"] = Field("both", description="Limit direction at a finite point. Both compares left and right; at infinity there is only one direction.")


class MathLinearSystemArgs(BaseModel):
    coefficients: list[list[str]] = Field(..., min_length=1, max_length=12,
        description="Matrix A, one equation per row, columns in variables order; integer, decimal or fraction strings, e.g. [['1/3','2'],['1','-1']].")
    constants: list[str] = Field(..., min_length=1, max_length=12,
        description="Right-hand side b, one number string per equation, e.g. ['1','0.5'].")
    variables: list[str] = Field(..., min_length=1, max_length=8,
        description="Distinct variable names in column order, e.g. ['x','y']. Required to label exact solutions.")


class MathValuesArgs(BaseModel):
    expression: str = Field(..., min_length=1, max_length=200, description="Expression in one variable; use ** for powers.")
    variable: Literal["x", "y", "t"] = "x"
    points: list[str] = Field(..., min_length=1, description="Ordered real finite constant strings, e.g. ['-1','0','1/3','pi']. Repeats are preserved. Variables and infinity are not points. Invalid points are reported per row.")


class MathMatrixArgs(BaseModel):
    matrix: list[list[str]] = Field(..., min_length=1, description="Nonempty rectangular array of rational number strings, e.g. [['1','2'],['3','4']]. Integers, finite decimals or integer fractions. Row/column errors identify the cell.")
    operation: Literal["determinant", "inverse", "rref", "multiply", "nullspace", "power", "transpose"] = "inverse"
    right_matrix: list[list[str]] | None = Field(None, min_length=1, description="Matrix B for multiply only: rational number strings. A columns must equal B rows. Returns the ordered matrix product A*B, not an elementwise product.")
    exponent: str | None = Field(None, min_length=1, description="Required for power only: signed decimal integer string, e.g. '3', '0' or '-2'. Square matrix. Zero returns identity; negative requires an invertible matrix. Not an elementwise power.")


class MathRationalTaylorArgs(BaseModel):
    numerator: str = Field(..., min_length=1, max_length=200, description="Numerator polynomial with rational coefficients.")
    denominator: str = Field(..., min_length=1, max_length=200, description="Original denominator polynomial, nonzero at the center even if factors cancel.")
    center: str = Field("0", min_length=1, max_length=200, description="Exact rational center: integer, finite decimal or integer fraction, e.g. '1/2'.")
    order: int = Field(3, ge=0, le=12, strict=True, description="Maximum Taylor polynomial degree, inclusive. Coefficients of powers0 through this degree are returned, including zeros.")
    variable: Literal["x", "y", "t"] = "x"


class MathPartialFractionsArgs(BaseModel):
    numerator: str = Field(..., min_length=1, max_length=200, description="Numerator polynomial over the rationals, e.g. 'x+3'. Existing arithmetic syntax with ** for powers.")
    denominator: str = Field(..., min_length=1, max_length=200, description="Nonzero denominator polynomial, e.g. '(x-1)*(x+1)'. Its original nonzero restriction remains even if factors cancel or the numerator is zero.")
    variable: Literal["x", "y", "t"] = "x"


class MathPolynomialGcdArgs(BaseModel):
    a: str = Field(..., min_length=1, max_length=200, description="First polynomial over the rationals, e.g. 'x**3-x'. Existing arithmetic grammar; no variable denominators.")
    b: str = Field(..., min_length=1, max_length=200, description="Second rational polynomial, e.g. 'x**2-1'. Either may be zero. Nonzero gcd/lcm are monic; both zero gives zero by convention.")
    variable: Literal["x", "y", "t"] = "x"


class MathPolynomialDivisionArgs(BaseModel):
    dividend: str = Field(..., min_length=1, max_length=200, description="Dividend polynomial with rational coefficients, e.g. 'x**3+2'. Existing polynomial arithmetic syntax; no variable denominators.")
    divisor: str = Field(..., min_length=1, max_length=200, description="Nonzero divisor polynomial, e.g. 'x**2+1'. Quotient/remainder are over the rationals; decimals preserve their written digits.")
    variable: Literal["x", "y", "t"] = "x"


class MathContinuedFractionArgs(BaseModel):
    value: str = Field(..., min_length=1, description="Exact rational number string: integer, finite decimal or integer fraction, e.g. '355/113', '-3/8' or '0.125'. Returns finite continued-fraction coefficients and convergents as exact strings; no pi, radicals or periodic irrationals.")


class MathIntegerPairArgs(BaseModel):
    a: str = Field(..., min_length=1, description="First signed decimal integer string, e.g. '-240'. No expressions, fractions, decimal points or base prefixes.")
    b: str = Field(..., min_length=1, description="Second signed decimal integer string, e.g. '46'. Returns nonnegative gcd/lcm, Bezout coefficients and divisions on absolute values. Integer results are strings; gcd/lcm(0,0)=0 by convention.")


class MathLinearCongruenceArgs(BaseModel):
    a: str = Field(..., min_length=1, description="Signed decimal integer coefficient of x, preserved as a string, e.g. '35'. No expressions or fractions.")
    b: str = Field(..., min_length=1, description="Signed decimal integer target, e.g. '14'. Use '1' to find an inverse when it exists.")
    modulus: str = Field(..., min_length=1, description="Nonzero signed decimal integer string, e.g. '28'; a negative modulus is normalized to its absolute value. Returns all solutions as residue+k*period or no_solution, with exact string values.")


class MathCongruenceCondition(BaseModel):
    residue: str = Field(..., min_length=1, description="Signed decimal integer residue string; no expressions, fractions or numeric JSON values.")
    modulus: str = Field(..., min_length=1, description="Nonzero signed decimal integer modulus string; a negative modulus is normalized to its absolute value.")


class MathCongruenceSystemArgs(BaseModel):
    constraints: list[MathCongruenceCondition] = Field(..., min_length=1, description="Simultaneous x=residue modulo modulus conditions, e.g. [{'residue':'2','modulus':'6'},{'residue':'5','modulus':'9'}]. Moduli need not be coprime. Returns the complete family or a gcd incompatibility proof.")


class MathStatisticsArgs(BaseModel):
    values: list[str] = Field(..., min_length=1, description="Observations as integer, decimal or fraction strings, preserving order and repeats. No missing values, expressions or weights. Returns exact descriptive statistics, with population N and sample N-1 denominators; sample is null for one observation.")


class MathBaseConvertArgs(BaseModel):
    number: str = Field(..., min_length=1, description="Signed integer string in source_base, e.g. '-FF', '0xFF' or '1010'. Optional standard prefixes for bases2/8/16, underscores between digits. No fractional digits or fixed-width machine words.")
    source_base: int = Field(10, ge=2, le=36)
    target_base: int = Field(2, ge=2, le=36)


class MathInterpolateArgs(BaseModel):
    points: list[list[str]] = Field(..., min_length=1, description="Ordered [abscissa, ordinate] pairs of integer, decimal or fraction strings, e.g. [['0','1'],['1/2','5/4'],['1','2']]. Abscissas must be distinct, including equivalent fractions/decimals.")
    variable: Literal["x", "y", "t"] = "x"


class SubjectArg(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description="Subject name, slug, unique prefix or id.")


class OptionalSubject(BaseModel):
    subject: str | None = Field(None, max_length=200, description="Subject name, slug, prefix or id; omit for all.")


class QuestionsSearchArgs(BaseModel):
    q: str | None = Field(None, max_length=500, description="Words to find (diacritics-insensitive); omit to list.")
    subject: str | None = Field(None, max_length=200)
    topic: str | None = Field(None, max_length=200, description="Topic title, id or number ('3', 'tema 3').")
    type: QType | None = None
    limit: int = Field(20, ge=1, le=200)
    with_answers: bool = Field(True, description="Include the answers (false when quizzing).")


class QuestionRef(BaseModel):
    id: str | None = Field(None, max_length=100, description="Question id.")
    prompt: str | None = Field(None, max_length=8000, description="The exact prompt, when there is no id.")
    subject: str | None = Field(None, max_length=200, description="Subject, to disambiguate a prompt.")


class OptionIn(BaseModel):
    id: str = Field(..., min_length=1, max_length=20)
    text: str = Field(..., min_length=1, max_length=4000)


class BlankIn(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    accepted: list[str] = Field(..., min_length=1, max_length=20)


class QuestionIn(BaseModel):
    """ExtractedQuestion (src/services/aiEngine.ts)."""

    type: QType
    prompt: str = Field(..., min_length=1, max_length=8000, description="Markdown (LaTeX allowed).")
    options: list[OptionIn] | None = Field(None, max_length=10, description="TEST: options with ids 'a','b',...")
    correctOptionIds: list[str] | None = Field(None, max_length=10, description="TEST: ids of the correct options.")
    modelAnswer: str | None = Field(None, max_length=16000, description="DESARROLLO/PRACTICO: the model answer.")
    keywords: list[str] | None = Field(None, max_length=30)
    numericAnswer: str | None = Field(None, max_length=200, description="PRACTICO: expected numeric result.")
    clozeText: str | None = Field(None, max_length=8000, description="COMPLETAR: text with {{blank1}} markers.")
    blanks: list[BlankIn] | None = Field(None, max_length=30)
    explanation: str | None = Field(None, max_length=8000)
    difficulty: int | None = Field(None, ge=1, le=5)
    origin: Literal["test", "examen_anterior", "clase", "alumno"] | None = None
    tags: list[str] | None = Field(None, max_length=30)


class QuestionsAddArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description="Existing subject (name, slug, prefix or id).")
    topic: str | None = Field(None, max_length=200, description="Topic title/id/number; a new title is created; omit for 'General'.")
    questions: list[QuestionIn] = Field(..., min_length=1, max_length=100)


class QuestionUpdateArgs(BaseModel):
    id: str = Field(..., min_length=1, max_length=100)
    prompt: str | None = Field(None, min_length=1, max_length=8000)
    options: list[OptionIn] | None = Field(None, max_length=10)
    correctOptionIds: list[str] | None = Field(None, max_length=10)
    modelAnswer: str | None = Field(None, max_length=16000)
    keywords: list[str] | None = Field(None, max_length=30)
    numericAnswer: str | None = Field(None, max_length=200)
    clozeText: str | None = Field(None, max_length=8000)
    blanks: list[BlankIn] | None = Field(None, max_length=30)
    explanation: str | None = Field(None, max_length=8000)
    difficulty: int | None = Field(None, ge=1, le=5)
    tags: list[str] | None = Field(None, max_length=30)
    notes: str | None = Field(None, max_length=8000, description="The user's personal note.")
    starred: bool | None = Field(None, description="Marked as difficult by the user.")
    topic: str | None = Field(None, max_length=200, description="Move to this topic (title, id or number).")


class QuestionDeleteArgs(BaseModel):
    id: str = Field(..., min_length=1, max_length=100)


class CardsDueArgs(BaseModel):
    subject: str | None = Field(None, max_length=200, description="Subject; omit for every subject.")
    deck: str | None = Field(None, max_length=200, description="Alias of subject (Hypatia compatibility).")
    topic: str | None = Field(None, max_length=200)
    limit: int = Field(10, ge=1, le=100)


class CardReviewArgs(BaseModel):
    id: str | int | None = Field(None, description="The question id from cards_due.")
    prompt: str | None = Field(None, max_length=8000, description="The prompt you showed. Always give it: it wins over the id.")
    front: str | None = Field(None, max_length=8000, description="Alias of prompt (Hypatia compatibility).")
    grade: Grade = Field(..., description="again (wrong/blank/'no me acuerdo'), hard (partly right), good (right), easy (instant and complete); or 0-3.")
    subject: str | None = Field(None, max_length=200, description="Subject, to disambiguate a prompt.")
    deck: str | None = Field(None, max_length=200, description="Alias of subject.")


class AnswerGradeArgs(BaseModel):
    id: str | None = Field(None, max_length=100)
    prompt: str | None = Field(None, max_length=8000, description="The prompt shown, when there is no id.")
    subject: str | None = Field(None, max_length=200)
    answer: str | list[str] | dict[str, str] = Field(..., description="The user's answer: free text; TEST: letters/ids/texts ('a, c'); COMPLETAR: text per blank (list or {blankId: text}).")


class OralCardNextArgs(BaseModel):
    subject: str | None = Field(None, max_length=200, description="Subject; omit for every subject.")
    deck: str | None = Field(None, max_length=200, description="Alias of subject.")
    topic: str | None = Field(None, max_length=200)
    exclude: list[str] = Field(default_factory=list, max_length=2000, description="Card ids already asked in this session (so a failed card is not asked again at once).")
    speak: bool = Field(True, description="Also synthesize the question (audio.path is a WAV on this PC).")


class OralCardAnswerArgs(BaseModel):
    id: str | None = Field(None, max_length=100, description="The card id from oral_card_next.")
    prompt: str | None = Field(None, max_length=8000, description="The prompt asked, when there is no id.")
    subject: str | None = Field(None, max_length=200)
    topic: str | None = Field(None, max_length=200)
    audio_path: str | None = Field(None, max_length=1000, description="Absolute path on this PC of the recorded answer (wav, mp3, webm, m4a, ogg...).")
    transcript: str | None = Field(None, max_length=8000, description="What the user said, when it is already transcribed (then no audio is needed).")
    record: bool = Field(True, description="Enter the grade in the spaced-repetition schedule. False only previews the comparison.")
    confirm_preview: str | None = Field(None, pattern=r"^[a-f0-9]{64}$", description="Confirm the latest previewToken once with its exact transcript and the chosen grade. No further evaluation.")
    grade: Grade | None = Field(None, description="Force again/hard/good/easy instead of the grade the comparison suggests.")
    speak_feedback: bool = Field(True, description="Also synthesize the feedback and the next question.")
    language: str = Field("es", max_length=12, description="Language of the answer for the transcription.")
    exclude: list[str] = Field(default_factory=list, max_length=2000, description="Card ids already asked in this session.")


class OralSpeakArgs(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    voice: str | None = Field(None, max_length=200, description="A voice of the family's voice studio; omit for the default one.")


class WeakTopicsArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200)
    limit: int = Field(10, ge=1, le=100)


class ExamMockArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200)
    n: int = Field(20, ge=1, le=100, description="Number of questions.")
    topic: str | None = Field(None, max_length=200)
    types: list[QType] | None = None
    save: bool = Field(True, description="Save it as an exam the PWA can practice ('Simulacro <date>').")


class KeyConceptsArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200)
    topic: str | None = Field(None, max_length=200)
    category: Literal["formula", "definition", "remark"] | None = None
    q: str | None = Field(None, max_length=200, description="Words that must appear in title or content.")
    limit: int = Field(50, ge=1, le=500)


class KeyConceptAddArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200)
    topic: str | None = Field(None, max_length=200)
    category: Literal["formula", "definition", "remark"]
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1, max_length=16000, description="Markdown with LaTeX.")
    tags: list[str] | None = Field(None, max_length=30)


class TextSource(BaseModel):
    kind: Literal["text"]
    text: str = Field(..., min_length=1, max_length=200_000)


class ScribeSource(BaseModel):
    kind: Literal["scribe"]
    session_id: str | None = Field(None, max_length=100)
    since: str | None = Field(None, max_length=40)
    until: str | None = Field(None, max_length=40)


class SourcesSource(BaseModel):
    kind: Literal["sources"]
    query: str | None = Field(None, max_length=500, description="Words to focus on within the subject's sources.")


class QuestionsSuggestArgs(BaseModel):
    source: Union[TextSource, ScribeSource, SourcesSource] = Field(..., discriminator="kind")
    subject: str = Field(..., min_length=1, max_length=200)
    topic: str | None = Field(None, max_length=200)
    n: int = Field(8, ge=1, le=30)
    types: list[QType] | None = Field(None, description="Allowed types; default TEST and DESARROLLO.")
    language: Literal["es", "en", "auto"] = "es"


class QuestionsSuggestAcceptArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200)
    topic: str | None = Field(None, max_length=200)
    drafts: list[QuestionIn] = Field(..., min_length=1, max_length=100)


class DeliverablesArgs(BaseModel):
    subject: str | None = Field(None, max_length=200)
    days: int = Field(30, ge=1, le=365)


class StudyCalendarArgs(BaseModel):
    date_from: date
    date_to: date
    subject: str | None = Field(None, description="Subject id/name; omit for all subjects.")
    include_completed: bool = False


class StudyPlanArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description="Subject name, slug, prefix or id.")
    exam_date: date | None = Field(None, description="Exam date YYYY-MM-DD; omit to reuse the saved plan's or the subject's date.")
    minutes_per_day: int | None = Field(None, ge=10, le=600, description="Study minutes available per day (default saved or 60).")
    rest_days: list[int] | None = Field(None, max_length=6, description="Weekdays without study: 0=Monday ... 6=Sunday.")
    mock_questions: int | None = Field(None, ge=5, le=100, description="Questions per timed mock exam (default 20).")
    mock_minutes: int | None = Field(None, ge=5, le=300, description="Minutes per timed mock exam (default 1.5 per question).")
    save: bool = Field(True, description="Keep these settings for the subject (the app and the family agenda show the plan).")


class StudyPlanClearArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description="Subject name, slug, prefix or id.")


class CardIn(BaseModel):
    front: str = Field(..., min_length=1, max_length=8000)
    back: str = Field(..., min_length=1, max_length=16000)
    tags: list[str] = Field(default_factory=list, max_length=30)
    source: str = Field("", max_length=1000)
    source_ref: str = Field("", max_length=500, description="Where the card came from, e.g. hoard://links/highlight/<id>; kept with the card.")


class CardsAddArgs(BaseModel):
    deck: str = Field(..., min_length=1, max_length=200, description="Subject name; created if missing.")
    cards: list[CardIn] = Field(..., min_length=1, max_length=100)


class PageCardAddArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description="Subject name; created if missing.")
    title: str | None = Field(None, max_length=300, description="Page title (the card's prompt); defaults to the HTML <title>/<h1>.")
    html: str | None = Field(None, max_length=3_000_000, description="The lesson as HTML. It is sanitized: no scripts, styles, forms or remote resources; images only as data: URIs.")
    markdown: str | None = Field(None, max_length=500_000, description="Alternative to html: Markdown (headings, lists, quotes, bold/italic/code).")
    topic: str | None = Field(None, max_length=200, description="Topic (title or number); created if missing, default 'Páginas'.")
    tags: list[str] | None = Field(None, max_length=30)
    source_ref: str = Field("", max_length=500, description="Where it came from; kept with the card.")


class PagesListArgs(BaseModel):
    subject: str | None = Field(None, max_length=200, description="Subject; omit for every subject.")
    due_only: bool = Field(False, description="Only the page cards that are due now (or never seen).")
    limit: int = Field(50, ge=1, le=200)


class LessonFromDocumentArgs(BaseModel):
    subject: str | None = Field(None, min_length=1, max_length=200, description="Subject name, created if missing. Omit it with source_id to use the subject of that source.")
    text: str | None = Field(None, max_length=400_000, description="The document text (Markdown or plain). Or give path.")
    path: str | None = Field(None, max_length=2000, description="A local file Hypatia can read (PDF, DOCX, EPUB, TXT...). Or give text.")
    source_id: str | None = Field(None, min_length=1, description="Indexed notebook source instead of text/path. Uses every indexed page or passage and deterministic cloze questions, independent of max_sections and use_model.")
    source_revision: str | None = Field(None, description="Pass sourceRevision from a preview to save that exact source revision.")
    title: str | None = Field(None, max_length=200, description="Lesson title; defaults to the document's.")
    topic: str | None = Field(None, max_length=200, description="Topic for the questions; default: the lesson title.")
    language: Literal["es", "en", "auto"] = "auto"
    max_sections: int = Field(10, ge=1, le=20)
    use_model: bool = Field(True, description="false: deterministic extraction only (no model call).")
    save: bool = Field(True, description="false: preview (full text, concepts and question drafts), nothing stored.")
    as_page_card: bool = Field(False, description="Also add the whole lesson as a page card in the review schedule.")
    source_ref: str = Field("", max_length=500, description="Address of the thing the document came from. Its questions are kept up to date with it.")


class LessonRef(BaseModel):
    lesson: str | None = Field(None, max_length=200, description="Lesson id, title or unique prefix; omit to list.")
    subject: str | None = Field(None, max_length=200, description="Limit to this subject.")
    section: int | None = Field(None, ge=1, description="One section: its text, concepts and questions to ask.")
    with_answers: bool = Field(False, description="Include the answers (false when quizzing).")


class ConceptMasteryArgs(BaseModel):
    lesson: str | None = Field(None, max_length=200, description="Lesson id, title or prefix; omit to cover the subject.")
    subject: str | None = Field(None, max_length=200)


class LessonDeleteArgs(BaseModel):
    lesson: str = Field(..., min_length=1, max_length=200)
    delete_questions: bool = Field(False, description="Also delete the lesson's questions from the bank (default keeps them).")


# ---------- helpers ----------

def _subject(services: Services, ref: str | None) -> dict | None:
    return services.resolve_subject(ref) if ref and ref.strip() else None


def _topic(services: Services, subject: dict | None, ref: str | None) -> dict | None:
    if not ref or not ref.strip():
        return None
    if subject is None:
        raise ValueError("A topic needs its subject.")
    return services.resolve_topic(subject["id"], ref)


def _topic_for_write(services: Services, subject: dict, ref: str | None) -> dict:
    if ref and ref.strip():
        try:
            return services.resolve_topic(subject["id"], ref)
        except LookupError:
            pass
    return bank.ensure_topic(services, subject["id"], ref)


def _question(services: Services, id: str | None, prompt: str | None, subject_ref: str | None) -> dict:
    if id:
        q = services.store.get("question", str(id))
        if q is not None:
            return q
    subject = _subject(services, subject_ref)
    if prompt and prompt.strip():
        found = bank.find_by_prompt(services, prompt, subject["id"] if subject else None)
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise ValueError(f"{len(found)} questions have that prompt; give the id or the subject.")
    raise LookupError(f"No question {'with id ' + str(id) if id else 'with that prompt'}.")


def _dump(items: list[BaseModel]) -> list[dict]:
    return [i.model_dump(exclude_none=True) for i in items]


def run_math_compute(_: Services, args: MathComputeArgs) -> dict:
    return compute_math(**args.model_dump())


def run_math_linear_system(_: Services, args: MathLinearSystemArgs) -> dict:
    return linear_system(args.coefficients, args.constants, args.variables)


def run_math_values(_: Services, args: MathValuesArgs) -> dict:
    return math_values(**args.model_dump())


def run_math_interpolate(_: Services, args: MathInterpolateArgs) -> dict:
    return interpolate(**args.model_dump())


def run_math_base_convert(_: Services, args: MathBaseConvertArgs) -> dict:
    return convert_base(**args.model_dump())


def run_math_matrix(_: Services, args: MathMatrixArgs) -> dict:
    return matrix_calculate(**args.model_dump())


def run_math_rational_taylor(_: Services, args: MathRationalTaylorArgs) -> dict:
    return rational_taylor(**args.model_dump())


def run_math_partial_fractions(_: Services, args: MathPartialFractionsArgs) -> dict:
    return partial_fractions(**args.model_dump())


def run_math_polynomial_gcd(_: Services, args: MathPolynomialGcdArgs) -> dict:
    return polynomial_gcd(**args.model_dump())


def run_math_polynomial_division(_: Services, args: MathPolynomialDivisionArgs) -> dict:
    return polynomial_division(**args.model_dump())


def run_math_continued_fraction(_: Services, args: MathContinuedFractionArgs) -> dict:
    return continued_fraction(**args.model_dump())


def run_math_integer_pair(_: Services, args: MathIntegerPairArgs) -> dict:
    return integer_pair(**args.model_dump())


def run_math_linear_congruence(_: Services, args: MathLinearCongruenceArgs) -> dict:
    return linear_congruence(**args.model_dump())


def run_math_congruence_system(_: Services, args: MathCongruenceSystemArgs) -> dict:
    return congruence_system(**args.model_dump())


def run_math_statistics(_: Services, args: MathStatisticsArgs) -> dict:
    return descriptive_statistics(**args.model_dump())


class StudyLocateArgs(BaseModel):
    kind: Literal["source", "citation", "question", "subject", "topic", "concept", "exam", "session",
                  "deliverable", "chat", "studio"]
    id: str = Field(..., min_length=1, max_length=200)
    chunk: int | None = Field(None, ge=1, le=2**53 - 1)


def run_study_locate(services: Services, args: StudyLocateArgs) -> dict:
    from .notebook import locate

    found = locate.locate(services, args.kind, args.id, args.chunk)
    passage = found.pop("passage", None)
    if args.chunk is not None and not passage:
        raise LookupError("Passage not found")
    return {**found, "uri": locate.address(args.kind, args.id, passage)}


# ---------- study tools ----------

def run_subjects_list(services: Services, _: Empty) -> dict:
    return {"subjects": bank.list_subjects(services)}


def run_topics_list(services: Services, args: SubjectArg) -> dict:
    subject = services.resolve_subject(args.subject)
    return {"subject": subject["name"], "subjectId": subject["id"], "topics": bank.list_topics(services, subject["id"])}


def run_questions_search(services: Services, args: QuestionsSearchArgs) -> dict:
    subject = _subject(services, args.subject)
    topic = _topic(services, subject, args.topic)
    hits = bank.search_questions(services, args.q, subject["id"] if subject else None, topic["id"] if topic else None,
                                 args.type, args.limit)
    titles = bank.topic_titles(services, subject["id"] if subject else None)
    return {"query": args.q, "count": len(hits), "questions": [bank.brief(h, args.with_answers, titles) for h in hits]}


def run_question_get(services: Services, args: QuestionRef) -> dict:
    q = _question(services, args.id, args.prompt, args.subject)
    if q.get("notebookSources"):
        from .notebook.studio import question_evidence
        return {"question": q, "evidence": question_evidence(services, q["id"])}
    return {"question": q}


def run_questions_add(services: Services, args: QuestionsAddArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    topic = _topic_for_write(services, subject, args.topic)
    out = []
    for item in _dump(args.questions):
        q, existing = bank.add_question(services, subject, topic, item)
        out.append({"id": q["id"], "existing": existing})
    return {"subject": subject["name"], "topic": topic.get("title"), "questions": out,
            "added": sum(1 for r in out if not r["existing"])}


def run_question_update(services: Services, args: QuestionUpdateArgs) -> dict:
    question = bank.get_question(services, args.id)
    patch = args.model_dump(exclude={"id", "topic"}, exclude_none=True)
    if args.topic:
        subject = services.store.get("subject", question.get("subjectId"))
        if subject is None:
            raise LookupError("The question's subject no longer exists.")
        patch["topicId"] = services.resolve_topic(subject["id"], args.topic)["id"]
    return {"question": bank.update_question(services, question, patch)}


def run_question_delete(services: Services, args: QuestionDeleteArgs) -> dict:
    bank.get_question(services, args.id)
    services.store.delete("question", args.id)
    return {"ok": True, "id": args.id}


def run_cards_due(services: Services, args: CardsDueArgs) -> dict:
    subject = _subject(services, args.subject or args.deck)
    topic = _topic(services, subject, args.topic)
    return study.due_queue(services, subject["id"] if subject else None, topic["id"] if topic else None, args.limit)


def run_card_review(services: Services, args: CardReviewArgs) -> dict:
    subject = _subject(services, args.subject or args.deck)
    question = study.pick_reviewed_question(services, str(args.id) if args.id is not None else None,
                                            args.prompt or args.front, subject["id"] if subject else None)
    return study.review(services, question, args.grade)


def run_answer_grade(services: Services, args: AnswerGradeArgs) -> dict:
    question = _question(services, args.id, args.prompt, args.subject)
    return grading.grade(services, question, args.answer)


def run_oral_card_next(services: Services, args: OralCardNextArgs) -> dict:
    subject = _subject(services, args.subject or args.deck)
    topic = _topic(services, subject, args.topic)
    return oral.next_card(services, subject["id"] if subject else None, topic["id"] if topic else None,
                          args.exclude, args.speak)


def run_oral_card_answer(services: Services, args: OralCardAnswerArgs) -> dict:
    subject = _subject(services, args.subject)
    topic = _topic(services, subject, args.topic)
    question = _question(services, args.id, args.prompt, args.subject)
    return oral.answer(services, question, transcript=args.transcript, audio_path=args.audio_path, record=args.record,
                       confirm_preview=args.confirm_preview,
                       grade=args.grade, speak_feedback=args.speak_feedback, language=args.language, exclude=args.exclude,
                       subject_id=subject["id"] if subject else None, topic_id=topic["id"] if topic else None)


def run_oral_speak(services: Services, args: OralSpeakArgs) -> dict:
    audio = oral.speak(services, args.text, args.voice)
    if audio is None:
        return {"ok": False, "note": "No voice answered: start the family's voice studio (Prospero's Hoard) or configure a tts model."}
    return {"ok": True, **audio}


def run_weak_topics(services: Services, args: WeakTopicsArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    return {"subject": subject["name"], "topics": study.weak_topics(services, subject["id"])[: args.limit]}


def run_exam_mock(services: Services, args: ExamMockArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    topic = _topic(services, subject, args.topic)
    return study.mock_exam(services, subject, args.n, topic["id"] if topic else None, args.types, args.save)


def run_study_stats(services: Services, args: OptionalSubject) -> dict:
    return study.stats(services, _subject(services, args.subject))


def run_key_concepts(services: Services, args: KeyConceptsArgs) -> dict:
    from .hashing import normalize_text

    subject = services.resolve_subject(args.subject)
    topic = _topic(services, subject, args.topic)
    items = services.store.list("keyConcept", subject["id"])
    if topic:
        items = [c for c in items if c.get("topicId") == topic["id"]]
    if args.category:
        items = [c for c in items if c.get("category") == args.category]
    if args.q:
        needle = normalize_text(args.q)
        items = [c for c in items if needle in normalize_text(f"{c.get('title', '')} {c.get('content', '')}")]
    items.sort(key=lambda c: (c.get("category") or "", c.get("order") or 0))
    keys = ("id", "category", "title", "content", "topicId", "tags")
    return {"subject": subject["name"], "count": len(items),
            "concepts": [{k: c[k] for k in keys if c.get(k) is not None} for c in items[: args.limit]]}


def run_key_concept_add(services: Services, args: KeyConceptAddArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    topic = _topic(services, subject, args.topic)
    concept, existing = bank.add_key_concept(services, subject, topic, args.category, args.title, args.content, args.tags)
    return {"concept": concept, "existing": existing}


def run_questions_suggest(services: Services, args: QuestionsSuggestArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    topic = _topic(services, subject, args.topic)
    try:
        return suggest.suggest(services, args.source.model_dump(), subject, topic, args.n,
                               list(args.types or ["TEST", "DESARROLLO"]), args.language)
    except suggest.SuggestInputError as error:
        raise ValueError(str(error)) from error


def run_questions_suggest_accept(services: Services, args: QuestionsSuggestAcceptArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    topic = _topic_for_write(services, subject, args.topic)
    return suggest.accept(services, subject, topic, _dump(args.drafts))


def run_deliverables_upcoming(services: Services, args: DeliverablesArgs) -> dict:
    subject = _subject(services, args.subject)
    rows = study.upcoming_deliverables(services, subject["id"] if subject else None, args.days)
    return {"days": args.days, "count": len(rows), "deliverables": rows}


def run_study_plan(services: Services, args: StudyPlanArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    return plan.build(services, subject, exam_date=args.exam_date.isoformat() if args.exam_date else None,
                      minutes_per_day=args.minutes_per_day, rest_days=args.rest_days, mock_questions=args.mock_questions,
                      mock_minutes=args.mock_minutes, save=args.save)


def run_study_plan_clear(services: Services, args: StudyPlanClearArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    return {"subject": subject.get("name"), "removed": plan.clear(services, subject["id"])}


def run_study_calendar_export(services: Services, args: StudyCalendarArgs) -> dict:
    subject = _subject(services, args.subject)
    return study_calendar.export_calendar(services, date_from=args.date_from, date_to=args.date_to,
                                         subject_id=subject["id"] if subject else None, include_completed=args.include_completed)


def run_page_card_add(services: Services, args: PageCardAddArgs) -> dict:
    if bool(args.html) == bool(args.markdown):
        raise ValueError("Give exactly one of html or markdown.")
    html = args.html or pages.markdown_to_html(args.markdown or "")
    subject, created = bank.ensure_subject(services, args.subject)
    topic = _topic_for_write(services, subject, args.topic or "Páginas")
    card, existing = pages.add_page(services, subject, topic, args.title or "", html, args.tags, args.source_ref)
    return {"id": card["id"], "title": card["prompt"], "subject": subject["name"], "subjectCreated": created,
            "topic": topic.get("title"), "existing": existing, "chars": len(card.get("modelAnswer") or ""),
            "tags": card.get("tags")}


def run_pages_list(services: Services, args: PagesListArgs) -> dict:
    subject = _subject(services, args.subject)
    rows = pages.list_pages(services, subject["id"] if subject else None, args.due_only, args.limit)
    return {"count": len(rows), "pages": rows}


def run_lesson_from_document(services: Services, args: LessonFromDocumentArgs) -> dict:
    try:
        if args.source_id:
            if args.text or args.path:
                raise ValueError("Elige una fuente indexada, un texto o un archivo.")
            subject = services.resolve_subject(args.subject or subject_of_sources(services, [args.source_id]))
            out = lessons.create_indexed(services, subject, args)
            if out.get("saved"):
                _remember_lesson(services, subject, out, f"hoard://hypatia/document/{args.source_id}", source_markdown(services, args.source_id) or "", args)
            return {**out, "subject": subject["name"], "subjectId": subject["id"], "subjectCreated": False}
        if args.source_revision:
            raise ValueError("Indica la fuente de la versión elegida.")
        if not args.subject:
            raise ValueError("Indica la asignatura.")
        text, doc_title, label = lessons.read_document(args.text, args.path)
        if args.save:
            subject, created = bank.ensure_subject(services, args.subject)
        else:  # a preview works for a subject that does not exist yet
            try:
                subject, created = services.resolve_subject(args.subject), False
            except LookupError:
                subject, created = {"id": "preview", "name": args.subject.strip()}, False
        out = lessons.create(services, subject, text, (args.title or doc_title or "").strip(), label, args.topic,
                             args.language, args.max_sections, args.use_model, args.save, args.as_page_card)
        if out.get("saved"):
            _remember_lesson(services, subject, out, args.source_ref or args.path or "", text, args)
    except lessons.LessonInputError as error:
        raise ValueError(str(error)) from error
    return {**out, "subject": subject["name"], "subjectId": subject.get("id"), "subjectCreated": created}


def _remember_lesson(services: Services, subject: dict, out: dict, uri: str, text: str, args: LessonFromDocumentArgs) -> None:
    lesson = lessons.resolve_lesson(services, out["lesson"]["id"], subject["id"])
    questions = [i for c in lesson["concepts"] for i in c.get("questionIds") or []]
    if questions and uri and not out.get("existing"):
        for ident in questions if args.source_ref else []:
            question = services.store.get("question", ident)
            if question and not question.get("sourceRef"):
                services.store.put("question", {**question, "sourceRef": bank.clean_source_ref(args.source_ref), "updatedAt": services.now_iso()})
        origins.remember(services, subject["id"], uri, args.title or lesson["title"], "text", text, questions,
                         type_=fm.type_of_file(args.path) if args.path else "", topic=lesson.get("topicId") or "")


def _lesson_scope(services: Services, ref: str | None, subject_ref: str | None) -> tuple[dict | None, dict | None]:
    subject = _subject(services, subject_ref)
    lesson = lessons.resolve_lesson(services, ref, subject["id"] if subject else None) if ref and ref.strip() else None
    return lesson, subject


def run_lesson_get(services: Services, args: LessonRef) -> dict:
    lesson, subject = _lesson_scope(services, args.lesson, args.subject)
    if lesson is None:
        rows = [lessons.summary_row(services, x) for x in lessons.list_lessons(services, subject["id"] if subject else None)]
        return {"count": len(rows), "lessons": rows}
    return lessons.teach(services, lesson, args.section, args.with_answers)


def run_concept_mastery(services: Services, args: ConceptMasteryArgs) -> dict:
    lesson, subject = _lesson_scope(services, args.lesson, args.subject)
    if lesson is not None:
        return lessons.mastery(services, lesson)
    if subject is None:
        raise ValueError("Give a lesson or a subject.")
    results = [lessons.mastery(services, x) for x in lessons.list_lessons(services, subject["id"])]
    weakest = sorted((dict(c, lesson=r["lesson"]) for r in results for c in r["concepts"] if c["level"] != "dominado"),
                     key=lambda c: (c["mastery"], c["attempts"]))[:10]
    return {"subject": subject["name"], "count": len(results),
            "lessons": [{k: r[k] for k in ("lessonId", "lesson", "mastery", "levels", "weakest")} for r in results],
            "weakestConcepts": weakest}


def run_lesson_delete(services: Services, args: LessonDeleteArgs) -> dict:
    return lessons.delete_lesson(services, lessons.resolve_lesson(services, args.lesson), args.delete_questions)


# ---------- Hypatia compatibility ----------

def run_cards_add(services: Services, args: CardsAddArgs) -> dict:
    subject, created = bank.ensure_subject(services, args.deck)
    topic = bank.ensure_topic(services, subject["id"], "Tarjetas")
    out = []
    for card in args.cards:
        data: dict[str, Any] = {"type": "DESARROLLO", "prompt": card.front, "modelAnswer": card.back, "origin": "alumno"}
        if card.tags:
            data["tags"] = card.tags
        if card.source.strip():
            data["explanation"] = f"Fuente: {card.source.strip()}"
        q, existing = bank.add_question(services, subject, topic, data, source_ref=card.source_ref)
        out.append({"id": q["id"], "existing": existing, **({"source_ref": q["sourceRef"]} if q.get("sourceRef") else {})})
    return {"deck": subject["name"], "subjectCreated": created, "cards": out, "count": len(out)}


def run_decks_list(services: Services, _: Empty) -> dict:
    subjects = bank.list_subjects(services)
    return {"decks": [{"id": s["id"], "name": s["name"], "cards": s["questions"], "due_now": s["due"],
                       "new": s["neverSeen"]} for s in subjects], "subjects": subjects}


SYN = "\nSinónimos: "

STUDY_TOOLS: list[Tool] = [
    Tool("math_linear_system", "Solve exact linear systems: unique, infinite or inconsistent. Keywords: sistemas, matrices."
         "\nA*x=b with integer/decimal/fraction strings, up to 12 equations and 8 named variables in column order. "
         "Returns exact solutions, original free-variable names, ranks, augmented RREF and substitution residuals. "
         "No study data is read or changed; inconsistent systems have no solution. Decimal points use '.'; 1/3 stays exact."
         + SYN + "sistema lineal, resolver sistemas de ecuaciones, Gauss, álgebra lineal, matriz ampliada.",
         MathLinearSystemArgs, ann(True), run_math_linear_system),
    Tool("math_interpolate", "Interpolate an exact polynomial from rational point pairs. Keywords: interpolación."
         "\nReturns exact/LaTeX polynomial, degree, descending coefficients and substitution residuals for each pair. "
         "Use number strings to preserve decimals and fractions, with distinct abscissas. Zero polynomial has null degree. "
         "Unique among polynomials of degree below the point count; this is not regression or prediction. No study data changes."
         + SYN + "interpolar, Lagrange, puntos, polinomio interpolador.", MathInterpolateArgs, ann(True), run_math_interpolate),
    Tool("math_base_convert", "Convert signed integers exactly between bases 2–36. Keywords: binario, hexadecimal."
         "\nReturns normalized source, target result, decimal and binary/octal/decimal/hex equivalents as strings. "
         "No floating-point rounding, fractional numbers, fixed bit width or two's complement. "
         "Standard Python integer input syntax, case-insensitive digits, optional base2/8/16 prefixes and underscores. "
         "Existing runtime integer conversion limits apply. No study data read or changed."
         + SYN + "convertir bases, base numérica, binario, octal, decimal, hexadecimal.", MathBaseConvertArgs, ann(True), run_math_base_convert),
    Tool("math_matrix", "Exact rational matrices: inverse, determinant, RREF, product, nullspace, powers and transpose. Matrices."
         "\nUse number-string rows with equal length. Determinant and inverse require square matrices; rref accepts rectangles. "
         "Returns original/exact matrix and determinant, inverse with A*inverse-I residuals, or RREF/rank/one-based pivot columns. "
         "For multiply, also provide right_matrix B; A columns must equal B rows. Returns both inputs, dimensions and exact A*B in that order, not elementwise multiplication. "
         "For nullspace, accepts rectangular matrices and returns rank, nullity, nullspace_basis_exact (each vector has A.columns coordinates), and A*v residuals for each vector. Empty basis means only the zero solution. This is a rational basis, not necessarily orthonormal or unique. "
         "For power, also provide exponent as a signed decimal integer string. Requires a square matrix; returns original_exponent, normalized exponent_exact and power_exact. Zero returns identity even for the zero matrix; negative powers of singular matrices report status singular and power_exact null. Uses matrix multiplication, not entrywise powers; existing runtime integer conversion limits apply. "
         "For transpose, accepts rectangular rational matrices and exchanges rows and columns, returning transpose_exact, transpose_rows and transpose_columns. No conjugation or study bank writes. "
         "Singular matrices have no inverse and report status singular; no symbolic entries or step-by-step proof. No study bank changes."
         + SYN + "determinante, matriz inversa, reducción por filas, rango, pivotes, Gauss-Jordan, producto de matrices, multiplicar matrices, núcleo, nullspace, kernel, sistema homogéneo, potencia de matriz, exponente entero, elevar matriz, transpuesta, traspuesta, transpose, intercambiar filas y columnas.", MathMatrixArgs, ann(True), run_math_matrix),
    Tool("math_rational_taylor", "Expand a rational function into an exact Taylor polynomial at a rational center. Keywords: Taylor."
         "\nGive numerator/denominator polynomials over QQ, center string, inclusive degree0..12 and variable x/y/t."
         " Returns centered/expanded polynomial, all coefficients including zeros, exact algebraic remainder,"
         " original denominator nonzero restriction and identity verification. Rejects centers outside the original domain,"
         " even for cancelled factors. No convergence radius, numerical error bound, transcendental/Laurent series,"
         " derivative steps or study bank changes."
         + SYN + "serie de Taylor racional, desarrollo local, Maclaurin, coeficientes exactos, resto exacto.", MathRationalTaylorArgs, ann(True), run_math_rational_taylor),
    Tool("math_partial_fractions", "Decompose a rational function into exact partial fractions. Keywords: fracciones parciales."
         "\nGive rational-coefficient numerator/denominator polynomials and one variable x, y or t."
         " Returns polynomial part, proper partial fractions, full decomposition, exact strings/LaTeX,"
         " residual and verification. Original denominator must remain nonzero, including cancelled factors or zero numerator."
         " Decomposition is over QQ: irreducible rational factors may remain. No algebraic/complex extension,"
         " pole solving, integration, derivation steps or study bank changes."
         + SYN + "fracciones simples, función racional, descomposición racional.", MathPartialFractionsArgs, ann(True), run_math_partial_fractions),
    Tool("math_polynomial_gcd", "Calculate monic rational polynomial gcd/lcm and exact Bezout coefficients. Keywords: MCD, MCM."
         "\nUse a/b strings in one variable x, y or t. Returns normalized inputs, monic nonzero gcd/lcm,"
         " u/v satisfying A*u+B*v=gcd, exact strings/LaTeX/degrees (null for zero), residual and verification."
         " Coefficients are not unique. If either input is zero lcm is zero; for both zero all results are zero by convention."
         " Over QQ: constants are units, so coprime means gcd=1. No multivariate polynomials, rational functions,"
         " Euclidean steps or study bank changes."
         + SYN + "MCD polinómico, MCM de polinomios, Bézout, Euclides extendido.", MathPolynomialGcdArgs, ann(True), run_math_polynomial_gcd),
    Tool("math_polynomial_division", "Divide univariate polynomials over the rationals with exact quotient and remainder."
         "\nUse dividend/divisor strings and variable x, y or t; divisor must not be zero."
         " Returns normalized polynomials, quotient/remainder exact strings and LaTeX, degrees (null for zero),"
         " A=B*Q+R identity, residual and verification. Remainder is zero or degree below the divisor."
         " No multivariate division, rational functions, long-division steps or study bank changes."
         + SYN + "división de polinomios, cociente, resto, división euclídea.", MathPolynomialDivisionArgs, ann(True), run_math_polynomial_division),
    Tool("math_continued_fraction", "Expand an exact rational into a finite continued fraction."
         "\nReturns original/normalized input, coefficient and convergent string arrays, notation, reconstructed rational and exact verification."
         " Integers, finite decimals and integer fractions only; negative inputs use floor quotients."
         " No floating-point rounding, irrational periods, best-approximation proof or study bank changes."
         + SYN + "fracciones continuas, convergentes, expansión racional.", MathContinuedFractionArgs, ann(True), run_math_continued_fraction),
    Tool("math_integer_pair", "Calculate exact integer gcd/lcm and Bezout coefficients. Keywords: MCD, MCM, Euclides."
         "\nUse two signed decimal integer strings. Returns nonnegative gcd/lcm, x/y with a*x+b*y=gcd, "
         "an exact identity check and Euclidean divisions of absolute values. Coefficients are not unique. "
         "For two zeros gcd/lcm and coefficients are zero by convention; with either zero lcm is zero. "
         "All integer values stay strings; runtime integer conversion limits apply. No prime factorization or study bank changes."
         + SYN + "máximo común divisor, mínimo común múltiplo, identidad de Bézout, algoritmo de Euclides.", MathIntegerPairArgs, ann(True), run_math_integer_pair),
    Tool("math_congruence_system", "Solve simultaneous integer congruences exactly. Keywords: teorema chino del resto."
         "\nSupply residue/modulus pairs as signed decimal strings. Handles noncoprime moduli, normalizes negatives, rejects zero moduli. "
         "Returns the complete x=residue+k*period family with canonical residue, positive lcm period and exact checks, "
         "or no_solution with the incompatible condition, prior class and gcd proof. All integer values are strings. "
         "No enumeration, factoring, model or study bank change."
         + SYN + "sistema de congruencias, teorema chino del resto generalizado, CRT, restos simultáneos.", MathCongruenceSystemArgs, ann(True), run_math_congruence_system),
    Tool("math_linear_congruence", "Solve a*x = b modulo an integer exactly. Keywords: congruencia, inverso modular."
         "\nUse signed decimal strings a,b,modulus. Nonzero modulus is normalized to absolute value. "
         "Returns gcd, Bezout identity and compatibility remainder. If compatible, residue+k*period for any integer k, "
         "with residue_count distinct residues modulo |modulus|; period1 means all integers. Otherwise no_solution. "
         "All integer results are strings; runtime conversion limits apply. No enumeration, CRT or study bank changes."
         + SYN + "congruencias lineales, aritmética modular, inverso multiplicativo, restos.", MathLinearCongruenceArgs, ann(True), run_math_linear_congruence),
    Tool("math_statistics", "Calculate exact descriptive statistics of rational observations. Keywords: media, mediana, varianza."
         "\nNumber strings preserve decimals, fractions, order and repeats. Returns count, sum, mean, median, min/max/range, "
         "sum of squared deviations, population variance/stddev (divide by N) and sample variance/stddev (divide by N-1). "
         "One observation has no sample variance/stddev: sample is null. No missing data, weights, inference or study bank changes."
         + SYN + "estadística descriptiva, promedio, mediana, dispersión, desviación típica, población, muestra.", MathStatisticsArgs, ann(True), run_math_statistics),
    Tool("math_values", "Evaluate an expression at ordered finite real constant points. Keywords: tabla de valores."
         "\nReturns each written point, its exact value and the expression's exact/approximate value. Repeated points retain order. "
         "Evaluates the original arithmetic tree before cancellation; x/x at zero is undefined, not a limit. "
         "Statuses distinguish evaluated, complex, undefined, invalid_point and unevaluated. Complex values use the native principal branches. "
         "No study bank is read or changed. Syntax and variable x/y/t are the same as math_compute."
         + SYN + "evaluar función, sustituir valores, tabla de valores, valores exactos.", MathValuesArgs, ann(True), run_math_values),
    Tool("math_compute", "Exact arithmetic, polynomials, roots, derivatives, integrals and limits. Keywords: matemáticas."
         "\nUses local symbolic calculation; no study data is read or changed. Syntax: ** for powers, one variable x/y/t, "
         "sqrt/sin/cos/exp/log. Solving supports polynomial degree up to 4. Integrate with lower+upper or neither; "
         "limit requires point and defaults to side=both. Endpoints accept oo/-oo. Returns exact/LaTeX, constant C for primitives, "
         "and explicit divergent/nonexistent/unevaluated status; not a step-by-step proof."
         " expand/factor use polynomials with rational coefficients; factor is over the rationals, not a root finder."
         + SYN + "calcular, desarrollar, expandir, factorizar, polinomios, resolver ecuación, derivar, integrar, integral definida, límite lateral, comprobar cuenta, matemáticas.", MathComputeArgs, ann(True), run_math_compute),
    Tool("study_locate", "Find the family address for an existing study or notebook item.\nSinónimos: dirección, abrir."
         "\nUse source and an optional chunk id for a passage, or citation with message:<id> or studio:<id>. "
         "Returns an address and location metadata without sending the item's content to the family.",
         StudyLocateArgs, ann(True), run_study_locate),
    Tool("subjects_list", "List the user's subjects with question counts, due today, exam date. Keywords: asignaturas, materias."
         "\nEvery subject of the exam-prep bank (same data as the Exam Coach PWA): questions, topics, due today, never seen, examDate."
         + SYN + "asignaturas, materias, qué estudio, listar asignaturas, mis asignaturas.", Empty, ann(True), run_subjects_list),
    Tool("topics_list", "List the topics (temas) of a subject in order, with question counts. Keywords: temas, temario."
         "\nNumbered 1..n: the number can be used as the topic reference in other tools ('3' or 'tema 3')."
         + SYN + "temas, temario, índice, lista de temas.", SubjectArg, ann(True), run_topics_list),
    Tool("questions_search", "Search the question bank by words, subject, topic or type. Keywords: buscar preguntas, banco."
         "\nFull-text, diacritics-insensitive; without q it lists. Set with_answers=false when quizzing."
         + SYN + "buscar pregunta, dónde tengo esto, preguntas del tema, banco de preguntas.", QuestionsSearchArgs, ann(True),
         run_questions_search),
    Tool("question_get", "Get one question with its answer, stats and notes, by id or exact prompt. Keywords: ver pregunta."
         "\nReturns the full stored record (options, correctOptionIds, modelAnswer, blanks, explanation, stats, notes)."
         " Questions linked to a notebook FAQ also return evidence.locations and evidence.relatedQuestionIds."
         + SYN + "ver pregunta, detalle de pregunta, respuesta de la pregunta.", QuestionRef, ann(True), run_question_get),
    Tool("questions_add", "Add exam questions to a subject (write): TEST, DESARROLLO, COMPLETAR, PRACTICO. Keywords: añadir preguntas."
         "\nExtractedQuestion shape. Idempotent per subject on the content hash (duplicates come back existing: true). "
         "The subject must exist; an unknown topic title is created. Only from material the user has."
         + SYN + "añadir pregunta, crear pregunta, nueva pregunta, guardar preguntas.", QuestionsAddArgs, ann(False, False, True),
         run_questions_add),
    Tool("question_update", "Edit a question's text, options, answer, tags, notes, starred or topic (write). Keywords: editar pregunta."
         "\nOnly the given fields change; the content hash is recomputed; syncs to the PWA."
         + SYN + "editar pregunta, corregir pregunta, marcar difícil, nota personal, mover de tema.", QuestionUpdateArgs,
         ann(False, False, True), run_question_update),
    Tool("question_delete", "Permanently delete a question (write, destructive). Keywords: borrar pregunta, eliminar."
         "\nThe deletion syncs to every device." + SYN + "borrar pregunta, eliminar pregunta, quitar pregunta.",
         QuestionDeleteArgs, ann(False, True, True), run_question_delete),
    Tool("cards_due", "Questions due for review now, to quiz the user in chat. Keywords: examíname, repaso, pendientes."
         "\nOverdue first, then never seen, then last failed. Includes the answers FOR YOU: show only the prompt (and options), "
         "never the answer, until the user has answered." + SYN + "repasar, pregúntame, quiz, examíname, qué me toca hoy, tarjetas pendientes.",
         CardsDueArgs, ann(True), run_cards_due),
    Tool("card_review", "Grade the question the user just answered: again/hard/good/easy (write). Keywords: calificar, acierto."
         "\nUpdates stats and the schedule like the PWA (SM-2, or FSRS if chosen in Ajustes). "
         "Pass the prompt you showed (it wins over the id). Call exactly once per "
         "real answer; never grade on the user's behalf. Returns the next due question."
         + SYN + "calificar, he acertado, he fallado, lo sabía, no lo sabía, siguiente pregunta.", CardReviewArgs,
         ann(False, False, False), run_card_review),
    Tool("page_card_add", "Add an HTML lesson as a page card that enters the review schedule (write). Keywords: página, lección.\n"
         "Reviewed whole with card_review (self-graded). Give html or markdown; html is sanitized (no scripts, styles or "
         "remote resources; images only as data: URIs). Idempotent per subject on the content.\n"
         "Sinónimos: tarjeta de página, lección HTML, repasar un resumen entero, página de estudio, guardar esta página.",
         PageCardAddArgs, ann(False, False, True), run_page_card_add),
    Tool("pages_list", "List the page cards (HTML lessons) with their next review. Keywords: páginas, lecciones.\n"
         "Optionally only those due now. Use cards_due to review them.\n"
         "Sinónimos: páginas de estudio, lecciones guardadas, qué páginas me tocan.",
         PagesListArgs, ann(True), run_pages_list),
    Tool("answer_grade", "Check the user's answer to a question: verdict, score, feedback. Keywords: corregir respuesta."
         "\nTEST/COMPLETAR deterministic; DESARROLLO/PRACTICO with a local model rubric (without one: matched keywords + "
         "modelAnswer for you to judge). Returns suggestedGrade for card_review. Saves nothing."
         + SYN + "corregir, evaluar respuesta, está bien mi respuesta, nota, puntuar.", AnswerGradeArgs, ann(True, False, False),
         run_answer_grade),
    Tool("oral_card_next", "Next due card to ask aloud, with the question already synthesized. Keywords: repaso oral, voz."
         "\nSame queue as cards_due (overdue, never seen, last failed) without page cards and without the ids in `exclude`. "
         "Returns the card (prompt, spoken text, options) and audio.path, a WAV of the question; no answer is included: "
         "oral_card_answer compares and grades." + SYN + "tarjeta oral, pregúntame de viva voz, repaso hablado, léeme la pregunta.",
         OralCardNextArgs, ann(True, False, False), run_oral_card_next),
    Tool("oral_card_answer", "Grade a spoken answer by meaning and record the review (write). Keywords: respuesta oral."
         "\nGive audio_path (it is transcribed by the family's speech-to-text) or transcript. The family model compares the answer "
         "with the expected one by meaning: verdict, covered (what was right), missing, feedback; the suggested grade enters "
         "the schedule exactly like card_review (record=false previews). Silence and the commands «repite», «siguiente», «parar» "
         "record nothing. Without a model, option and fill-in cards are graded by rule and open ones return needsSelfGrade. "
         "Returns feedbackAudio, the next card and literal evidence (ambiguous means repeated). To correct a transcript, "
         "preview each edit with record=false. Confirm once with id, transcript, grade and confirm_preview=previewToken "
         "from that preview. Confirmation returns the saved review without evaluating again." + SYN + "respuesta hablada, corregir de viva voz, transcribir respuesta, nota oral.",
         OralCardAnswerArgs, ann(False, False, False), run_oral_card_answer),
    Tool("oral_speak", "Synthesize a text with the family voice and get the WAV path. Keywords: leer en voz alta."
         "\nUsed for the questions and the feedback of oral cards; also makes a spoken answer to try oral_card_answer without a "
         "microphone. The same text and voice are synthesized once." + SYN + "leer texto, voz, audio de prueba, texto a voz.",
         OralSpeakArgs, ann(False, False, True), run_oral_speak),
    Tool("weak_topics", "Rank a subject's topics by weakness: accuracy, failed, overdue, never seen. Keywords: puntos débiles."
         "\nScore 0-100 (higher = weaker) per topic." + SYN + "temas flojos, qué me cuesta, dónde fallo, puntos débiles, qué repasar.",
         WeakTopicsArgs, ann(True), run_weak_topics),
    Tool("exam_mock", "Build a mock exam weighted to weak topics and save it for the PWA (write). Keywords: simulacro, examen."
         "\nReturns the questions WITHOUT answers for a chat exam and saves an exam 'Simulacro <date>' (save=false to skip)."
         + SYN + "simulacro, examen de prueba, hazme un examen, test de práctica.", ExamMockArgs, ann(False, False, False),
         run_exam_mock),
    Tool("study_stats", "Study statistics per subject: seen %, accuracy, due today, streak, days to exam. Keywords: progreso."
         "\nAlso upcoming deliverables per subject." + SYN + "estadísticas, cómo voy, racha, progreso, cuánto falta para el examen.",
         OptionalSubject, ann(True), run_study_stats),
    Tool("key_concepts", "List a subject's key concepts: formulas, definitions, remarks. Keywords: conceptos clave, fórmulas."
         "\nFilter by topic, category or words." + SYN + "conceptos clave, fórmulas, definiciones, chuleta, resumen de fórmulas.",
         KeyConceptsArgs, ann(True), run_key_concepts),
    Tool("key_concept_add", "Add a key concept (formula, definition or remark) to a subject (write). Keywords: añadir concepto."
         "\nIdempotent on the concept hash within the subject." + SYN + "añadir fórmula, guardar definición, nuevo concepto clave.",
         KeyConceptAddArgs, ann(False, False, True), run_key_concept_add),
    Tool("questions_suggest", "Draft exam questions from text, a transcript or notebook sources (nothing saved). Keywords: proponer."
         "\nSource kind text | scribe (session_id or since/until) | sources (the subject's indexed notebook, optional query). "
         "Returns drafts to show the user, or `material` + `note` when no model is available (then draft them yourself)."
         + SYN + "sugerir preguntas, genera preguntas, preguntas de mis apuntes, preguntas de la clase.", QuestionsSuggestArgs,
         ann(False, False, False), run_questions_suggest),
    Tool("questions_suggest_accept", "Save the question drafts the user accepted (write). Keywords: guardar sugeridas, aceptar."
         "\nSame effect as questions_add (dedupe by content hash)." + SYN + "acepta las preguntas, guarda las sugeridas.",
         QuestionsSuggestAcceptArgs, ann(False, False, True), run_questions_suggest_accept),
    Tool("lesson_from_document", "Turn a document into a guided lesson: sections, concepts, questions (write). Keywords: enséñame.\n"
         "Give source_id for an indexed notebook lesson with passage-linked cloze cards, or text or a file path (PDF, DOCX...). Splits into sections, extracts key concepts per section with the local "
         "model (deterministic rules if none answers), drafts one question per concept and stores them in the bank so the "
         "schedule reviews them; save=false previews. Idempotent per document. Teach it with lesson_get.\n"
         "Sinónimos: enséñame este documento, lección de un PDF, estudiar este texto, explícame este tema, guía de estudio.",
         LessonFromDocumentArgs, ann(False, False, True), run_lesson_from_document),
    Tool("lesson_get", "List lessons, or get one with the flow to teach it: read a section, then its questions. Keywords: lección.\n"
         "Without lesson: every lesson with mastery. With lesson: outline and interleaved flow (questions without answers); "
         "with section=n: that section's text, concepts and questions.\n"
         "Sinónimos: abrir lección, siguiente sección, mis lecciones, continuar la lección.", LessonRef, ann(True), run_lesson_get),
    Tool("concept_mastery", "Mastery per concept of a lesson (or all of a subject's), from the review history. Keywords: dominio.\n"
         "Recency-weighted accuracy x confidence, level (sin ver, débil, en progreso, dominado), due now and what to reteach. "
         "Computed from reviews; nothing stored.\n"
         "Sinónimos: dominio por concepto, qué conceptos domino, qué me falta de la lección, conceptos débiles.",
         ConceptMasteryArgs, ann(True), run_concept_mastery),
    Tool("lesson_delete", "Delete a lesson (write, destructive); its questions stay unless delete_questions. Keywords: borrar lección.\n"
         "Lets you rebuild a lesson from the same document.\nSinónimos: eliminar lección, rehacer lección.",
         LessonDeleteArgs, ann(False, True, True), run_lesson_delete),
    Tool("study_plan", "Day-by-day study plan until the exam date: reviews, new cards, timed mocks. Keywords: plan de estudio."
         "\nComputed from the bank and the review schedule (no model): reviews due each day, unseen cards spread so all are "
         "studied before the last days, timed mock exams weighted to weak topics (weekly and ~3 days before), a final review "
         "day. Returns todayPlan.questionIds to quiz now, weak topics and warnings when a day exceeds the minutes. "
         "save=true keeps the settings; the family agenda then shows each study day."
         + SYN + "plan de estudio, organízame hasta el examen, calendario de repaso, cuánto tengo que estudiar al día, simulacro.",
         StudyPlanArgs, ann(False, False, True), run_study_plan),
    Tool("study_calendar_export", "Export saved study deadlines as iCalendar. Keywords: calendario, ICS, entregas, exámenes."
         "\nPreview an explicit date range. Read-only; exact dates and saved local times, stable UIDs, excluded items with reasons. "
         "No teacher records, grades, reminders or inferred study sessions."
         + SYN + "exportar calendario, fechas de entrega, agenda de exámenes, descargar ICS.",
         StudyCalendarArgs, ann(True), run_study_calendar_export),
    Tool("deliverables_upcoming", "Upcoming deliverables (activities, tests, exams) with due dates. Keywords: entregas, plazos."
         "\nPending items due within `days`, soonest first." + SYN + "entregas, qué tengo que entregar, plazos, fechas límite.",
         DeliverablesArgs, ann(True), run_deliverables_upcoming),
]

COMPAT_TOOLS: list[Tool] = [
    Tool("cards_add", "Alias of questions_add (Hypatia compatibility): add flashcards as DESARROLLO questions (write)."
         "\n{deck, cards:[{front, back, tags, source, source_ref}]}: deck = subject (created if missing), topic 'Tarjetas', "
         "front = prompt, back = modelAnswer; source_ref (e.g. hoard://links/highlight/<id>) is stored with the card." + SYN + "añadir tarjeta, crear tarjeta, flashcard, memorizar esto.", CardsAddArgs,
         ann(False, False, True), run_cards_add),
    Tool("decks_list", "Alias of subjects_list (Hypatia compatibility): subjects as decks with counts and due now."
         "\nSame data as subjects_list." + SYN + "mazos, barajas, listar mazos.", Empty, ann(True), run_decks_list),
]

LINK_HEALTH = "hypatia_link_health"

TOOLS: list[Tool] = STUDY_TOOLS + list(NOTEBOOK_TOOLS) + COMPAT_TOOLS + TEACHER_TOOLS
TOOLS.append(Tool(LINK_HEALTH, "Check the HTTP tool connection. Comprobar la conexión HTTP de herramientas."
                  "\nSinónimos: estado de la conexión.",
                  Empty, ann(True), lambda svc, args: {"ok": True, "app": "hypatia", "version": __version__}))
TOOLS += [
    Tool("record_get", "Read one study-bank record by its exact kind and id, including all native fields. Keywords: objeto."
         + SYN + "ver objeto, asignatura, tema, sesion, examen, entrega.",
         RecordRef, ann(True), run_record_get),
    Tool("record_patch", "Atomically edit only changed fields of an existing study-bank record. Keywords: editar campos.\n"
         "Read with record_get first. Omitted fields retain their latest values, including concurrent edits. "
         "Null removes an optional field; arrays and nested objects replace their entire field. "
         "Unknown ids never create records. Teacher objects retain their separate local-only sync store. "
         "Notebook chats use their existing tools."
         + SYN + "editar campos, cambios parciales, conservar cambios, actualizar objeto.",
         RecordPatchArgs, ann(False), run_record_patch),
]

from . import rehearsal  # noqa: E402 — objection rehearsal of a Cicero deck

AGENT_INSTRUCTIONS += (
    "\nObjection rehearsal of a presentation: rehearsal_prepare turns a Cicero deck (read through the Hub) into a subject with "
    "one hard question per slide, its expected answer and the verbatim evidence; rehearsal_check judges each slide's text and "
    "notes against them and sends the slides that do not hold back to Cicero as defects (deck_defects_receive). After the slide "
    "is fixed, rehearsal_check again closes them. rehearsal_undo takes back the last check or the rehearsal itself.")
TOOLS += [
    Tool("rehearsal_prepare", "Prepare an objection rehearsal from a Cicero deck: hard questions per slide with evidence."
         "\nOne topic per slide, one open question per objection (expected answer, keywords, verbatim quotes in the explanation). "
         "Pass objections, or let the model draft them from the slides and their sources. Read through the Hub, or pass deck. "
         "Undo: rehearsal_undo." + SYN + "ensayo de objeciones, preguntas difíciles, preparar la defensa, presentación de Cicero.",
         rehearsal.PrepareArgs, ann(False), rehearsal.prepare),
    Tool("rehearsal_check", "Check each slide against its objections and send the weak ones back to Cicero as defects."
         "\nJudges the slide text and speaker notes with the model (keywords without one). send=true delivers the verdict to "
         "Cicero's deck_defects_receive, which closes the defects a fixed slide no longer has; unjudged objections stay open there. "
         "Undo: rehearsal_undo."
         + SYN + "comprobar el ensayo, diapositivas flojas, devolver defectos, ¿aguanta la objeción?",
         rehearsal.CheckArgs, ann(False), rehearsal.check),
    Tool("rehearsal_get", "Read a rehearsal: its objections per slide and the last verdict of each. Keywords: ensayo."
         + SYN + "estado del ensayo, objeciones pendientes, qué diapositivas fallan.",
         rehearsal.RehearsalRef, ann(True), rehearsal.get),
    Tool("rehearsal_undo", "Take back a rehearsal's last write: the last check (and its verdict in Cicero) or the rehearsal."
         "\nWith no check left it removes the questions, topics and subject it created." + SYN + "deshacer el ensayo, deshacer la comprobación.",
         rehearsal.RehearsalRef, ann(False, True), rehearsal.undo),
]

from . import knowledge_backend  # noqa: E402 - the library search backend setting

TOOLS += [
    Tool("knowledge_backend", "Read or change where library search is answered: local, shadow or mopple."
         "\nlocal (default) is unchanged; shadow answers locally and compares with the family memory in the background; "
         "mopple lets the family memory rank and answers from the local library, falling back to it. Applies to the next search, no restart. HYPATIA_KNOWLEDGE_BACKEND, "
         "when set, wins over the saved value." + SYN + "b\u00fasqueda en sombra, memoria de la familia, ajuste del backend.",
         knowledge_backend.KnowledgeBackendArgs, ann(False, idempotent=True), knowledge_backend.run_tool),
]

TOOLS += FAMILY_STUDY_TOOLS
TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}


def tool_catalog() -> list[dict]:
    return [{"name": t.name, "description": t.description, "annotations": t.annotations,
             "inputSchema": t.input_model.model_json_schema(by_alias=True)} for t in TOOLS]


def call_tool(services: Services, name: str, arguments: dict | None) -> Any:
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        raise KeyError(f"Unknown tool: {name}")
    return tool.run(services, tool.input_model.model_validate(arguments or {}))
