"""Where a stated result in an evidence report stands: published, formalized, or compiled here.

Three separate things are recorded for a report (a reading in Evidence) and never merged:

* **manuscript** — the statement as published, its version and link;
* **formalization** — a link to a formal artifact (for example a Lean file or project), the declaration that states the
  result and the coverage its authors declare (none, partial or complete); its presence says nothing about validity;
* **local check** — what happened when *this machine* ran the proof checker on the artifact: passed, failed or not run,
  with the tool version, the ``sorry``/``admit`` holes and extra axioms found, whether the named declaration is in the
  files, and what the record said when it ran.

The level shown is derived from those facts only and never says more than they do. A run that passed shows that the
files compile; it is tied to the statement only through the declaration named in the record, and a person confirms that
the declaration says the same thing as the statement. The run goes stale when the statement, the version, the links,
the declared coverage, the declaration name, the path or the files change, or when the files are gone.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .local_proof import check_identity

KEY = "studyEvidenceProof:{}"
MAX_FILES = 400
#: Fields of the record a local run depends on: a change in any of them makes the run stale.
BASIS = ("version", "manuscript_url", "formal_url", "formal_path", "formal_coverage", "formal_theorem")
LEVELS = {
    "compiled": {"es": "Compila aquí, con la declaración enlazada", "en": "Compiles here, linked declaration"},
    "compiled_partial": {"es": "Formalización parcial que compila aquí", "en": "Partial formalization compiles here"},
    "compiled_unlinked": {"es": "Compila aquí, sin enlazar al enunciado", "en": "Compiles here, not linked to the statement"},
    "check_failed": {"es": "La comprobación local falla", "en": "Local check fails"},
    "formalization_unchecked": {"es": "Formalización disponible, sin comprobar", "en": "Formalization available, not checked"},
    "manuscript": {"es": "Solo manuscrito publicado", "en": "Published manuscript only"},
}
UNCHECKED_WARNING = {
    "es": "Que exista un fichero de demostración formal no prueba el resultado: falta ejecutar la comprobación local.",
    "en": "A formal proof file being present does not prove the result: run the local check.",
}
COMPILED_CAVEAT = {
    "es": "Compilar muestra que los ficheros son correctos para el comprobador. Que la declaración enlazada diga lo mismo que el enunciado lo confirma una persona.",
    "en": "Compiling shows the files are correct for the checker. A person confirms that the linked declaration says the same as the statement.",
}


class ProofRecordBody(BaseModel):
    statement: str = Field("", max_length=4000, description="The result as stated. Empty: the report's claim.")
    version: str = Field("", max_length=120, description="Manuscript version or date (v2, 2026-12-12…).")
    manuscript_url: str = Field("", max_length=600)
    formal_url: str = Field("", max_length=600, description="Link to the formal artifact, if one exists.")
    formal_path: str = Field("", max_length=600, description="Local file or folder of the formalization, for the local check.")
    formal_theorem: str = Field("", max_length=200, description="Name of the declaration in the files that states the result.")
    formal_coverage: Literal["none", "partial", "complete"] = Field(
        "none", description="Coverage the authors declare. Never read as validity.")
    note: str = Field("", max_length=2000)


class ProofRecordArgs(ProofRecordBody):
    id: str


class ProofGetArgs(BaseModel):
    id: str


class ProofCheckArgs(BaseModel):
    id: str
    timeout_s: int = Field(600, ge=10, le=3600)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _lean_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    files = sorted(p for p in path.rglob("*.lean") if ".lake" not in p.parts and "lake-packages" not in p.parts)
    return files[:MAX_FILES]


def _strip_comments(text: str) -> str:
    text = re.sub(r"/-.*?-/", " ", text, flags=re.S)
    return re.sub(r"--[^\n]*", " ", text)


def scan(path: Path, theorem: str = "") -> dict:
    """Holes, extra axioms, whether ``theorem`` is declared, and one digest of everything the checker reads."""
    files = _lean_files(path)
    digest = hashlib.sha256()
    holes, axioms, found = 0, [], False
    path = path.resolve()
    root = path if path.is_dir() else path.parent
    short = theorem.rsplit(".", 1)[-1] if theorem else ""
    declared = re.compile(r"^\s*(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable)\s+)*(?:theorem|lemma|def|abbrev|instance)\s+"
                          r"(?:\S*\.)?" + re.escape(short) + r"(?![\w.'])", re.M) if short else None
    for extra in ("lakefile.lean", "lakefile.toml", "lean-toolchain", "lake-manifest.json"):
        if (root / extra).is_file():
            digest.update(extra.encode() + b"\0" + (root / extra).read_bytes())
    for file in files:
        raw = file.read_text(encoding="utf-8", errors="replace")
        digest.update(str(file.relative_to(root)).encode() + b"\0" + raw.encode("utf-8"))
        code = _strip_comments(raw)
        holes += len(re.findall(r"\b(?:sorry|admit)\b", code))
        axioms += re.findall(r"^\s*(?:private\s+)?axiom\s+([^\s:(]+)", code, flags=re.M)
        found = found or bool(declared and declared.search(code))
    return {"files": len(files), "holes": holes, "axioms": axioms[:50], "theorem_found": found,
            "artifact_digest": digest.hexdigest()}


def _run(command: list[str], cwd: Path, timeout_s: int) -> subprocess.CompletedProcess:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(command, cwd=str(cwd), capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout_s, creationflags=flags)


def _portable_lean(data_dir: Path) -> Path | None:
    candidate = data_dir / "tools" / "lean" / "bin" / ("lean.exe" if os.name == "nt" else "lean")
    return candidate if candidate.is_file() and os.access(candidate, os.X_OK) else None


def checker_sources(data_dir: Path) -> dict:
    """Availability only. Do not execute a version manager or disclose local paths in health."""
    lean = "path" if shutil.which("lean") else "portable" if _portable_lean(data_dir) else None
    return {"lean": lean, "lake": "path" if shutil.which("lake") else None}


def _checker(path: Path, data_dir: Path) -> tuple[list[str] | None, Path, str]:
    """The command that checks ``path``, where to run it and which tool it is (None when no checker is installed)."""
    path = path.resolve()
    root = path if path.is_dir() else path.parent
    project = next((d for d in [root, *root.parents] if (d / "lakefile.lean").is_file() or (d / "lakefile.toml").is_file()), None)
    lake, lean = shutil.which("lake"), shutil.which("lean")
    if project is not None and lake:
        return ([lake, "build"] if path.is_dir() else [lake, "env", "lean", str(path)]), project, "lake"
    if path.is_file() and lean:
        return [lean, str(path)], root, "lean"
    # The optional runtime never starts Lake, resolves project dependencies or overrides a pinned toolchain.
    if path.is_file() and path.suffix.lower() == ".lean" and project is None:
        portable = _portable_lean(data_dir)
        if portable and not any((d / "lean-toolchain").is_file() for d in [root, *root.parents]):
            return [str(portable.resolve()), str(path)], root, "lean"
    return None, root, ""


def _statement(report: dict, record: dict) -> str:
    return (record.get("statement") or report.get("claim") or "").strip()


def _source(record: dict) -> dict:
    return {key: record.get(key) or "" for key in BASIS}


def _stale(report: dict, record: dict, check: dict) -> list[str]:
    reasons = []
    if check.get("statement_digest") != _sha(_statement(report, record)):
        reasons.append("statement")
    basis = check.get("basis") or {}
    reasons += [key for key in BASIS if (record.get(key) or "") != (basis.get(key) or "")]
    path = Path(record.get("formal_path") or "").expanduser()
    if not record.get("formal_path") or not path.exists():
        reasons.append("missing")
    elif check.get("artifact_digest") and scan(path, record.get("formal_theorem", ""))["artifact_digest"] != check["artifact_digest"]:
        reasons.append("files")
    return reasons


def status(report: dict, record: dict | None, language: str = "es") -> dict:
    """The three facts and the level they support, for one report."""
    record = record or {}
    lang = "en" if language == "en" else "es"
    formal = bool(record.get("formal_url") or record.get("formal_path"))
    coverage = record.get("formal_coverage", "none") if formal else "none"
    check = record.get("check")
    stale = _stale(report, record, check) if check else []
    current = bool(check) and not stale
    if current and check["result"] == "passed":
        if not (record.get("formal_theorem") and check.get("theorem_found")):
            level = "compiled_unlinked"
        elif coverage == "complete" and not check.get("holes") and not check.get("axioms"):
            level = "compiled"
        else:
            level = "compiled_partial"
    elif current and check["result"] == "failed":
        level = "check_failed"
    elif formal:
        level = "formalization_unchecked"
    else:
        level = "manuscript"
    out = {
        "level": level, "label": LEVELS[level][lang], "statement": _statement(report, record),
        "manuscript": {"version": record.get("version", ""), "url": record.get("manuscript_url", "")},
        "formalization": {"available": formal, "url": record.get("formal_url", ""), "path": record.get("formal_path", ""),
                          "theorem": record.get("formal_theorem", ""), "coverage": coverage},
        "check": {**{k: v for k, v in check.items() if k != "basis"}, "current": current, "stale": stale}
        if check else {"result": "not_run", "current": False, "stale": []},
        "note": record.get("note", ""),
        "updatedAt": record.get("updatedAt"),
    }
    identity = record.get("identity")
    if (identity and identity["statement"] == out["statement"] and identity["source"] == _source(record)
            and identity["reportId"] == report["id"]):
        out["identity"] = identity
    if level == "formalization_unchecked":
        out["warning"] = UNCHECKED_WARNING[lang]
    if level.startswith("compiled"):
        out["caveat"] = COMPILED_CAVEAT[lang]
    return out


def _record(services, report_id: str) -> dict | None:
    return services.store.kv_get(KEY.format(report_id))


def get(services, args: ProofGetArgs) -> dict:
    from . import evidence
    report = evidence.get(services, args.id)
    return status(report, _record(services, args.id))


def record(services, args: ProofRecordArgs) -> dict:
    """Record what is published and what formalization exists. A local run is kept and goes stale if its basis changed."""
    from . import evidence
    report = evidence.get(services, args.id)
    previous = _record(services, args.id) or {}
    fields = args.model_dump(exclude={"id"})
    fields["statement"] = " ".join(fields["statement"].split()) if fields["statement"].strip() else ""
    saved = {**fields, "updatedAt": services.now_iso()}
    if previous.get("identity"):
        saved["identity"] = previous["identity"]
    if previous.get("check"):
        saved["check"] = previous["check"]
    services.store.kv_set(KEY.format(args.id), saved)
    return status(report, saved)


def check_polynomial(services, args: ProofGetArgs) -> dict:
    """Check the saved statement itself, never a proof artifact or its coverage."""
    from . import evidence
    with services.db.tx():
        report = evidence.get(services, args.id)
        saved = _record(services, args.id)
        if not saved:
            raise ValueError("Record the manuscript before checking its statement.")
        statement = _statement(report, saved)
        receipt = {**check_identity(statement), "statement": statement, "source": _source(saved),
                   "reportId": args.id, "reportRef": report["reportRef"], "attemptedAt": services.now_iso()}
        saved["identity"] = receipt
        services.store.kv_set(KEY.format(args.id), saved)
        return status(report, saved)


def check(services, args: ProofCheckArgs) -> dict:
    """Run the proof checker of this machine on the formalization and keep exactly what happened."""
    from . import evidence
    report = evidence.get(services, args.id)
    saved = _record(services, args.id)
    if not saved or not saved.get("formal_path"):
        raise ValueError("Record the local file or folder of the formalization (formal_path) before checking it.")
    path = Path(saved["formal_path"]).expanduser()
    if not path.exists():
        raise ValueError("The formalization path does not exist on this machine.")
    found = scan(path, saved.get("formal_theorem", ""))
    result = {"statement_digest": _sha(_statement(report, saved)), "basis": _source(saved),
              "at": services.now_iso(), **found}
    command, cwd, tool = _checker(path, services.config.data_dir)
    if found["files"] == 0:
        result.update(result="not_run", reason="No formal proof files were found at that path.")
    elif command is None:
        result.update(result="not_run", reason="No compatible checker is installed for this path. Portable Lean only checks standalone .lean files.")
    else:
        started = time.monotonic()
        try:
            done = _run(command, cwd, args.timeout_s)
            output = (done.stdout or "") + (done.stderr or "")
            result.update(result="passed" if done.returncode == 0 else "failed", exit_code=done.returncode,
                          tool=tool, output_tail=output[-1500:])
        except OSError as exc:
            result.update(result="not_run", reason=f"Could not launch {tool} ({type(exc).__name__}).", tool=tool)
        except subprocess.TimeoutExpired:
            result.update(result="failed", reason=f"The checker did not finish in {args.timeout_s} s.", tool=tool)
        result["seconds"] = round(time.monotonic() - started, 1)
        try:
            version = _run([command[0], "--version"], cwd, 30)
            result["tool_version"] = (version.stdout or version.stderr or "").strip()[:200]
        except Exception:  # noqa: BLE001 - the version is informative
            pass
    # A long compiler run must not undo changes made while it was running.
    with services.db.tx():
        latest = _record(services, args.id)
        if not latest or any(latest.get(k) != saved.get(k) for k in ("statement", "formal_path")) or _source(latest) != _source(saved):
            raise ValueError("The manuscript changed during compilation. Run the check again.")
        saved = {**latest, "check": result}
        services.store.kv_set(KEY.format(args.id), saved)
        return status(report, saved)


def inherit(services, base_id: str, updated_id: str) -> None:
    """A new revision of a report starts from its predecessor's record; a changed statement makes the run stale."""
    if base_id == updated_id or _record(services, updated_id):
        return
    previous = _record(services, base_id)
    if previous:
        services.store.kv_set(KEY.format(updated_id), {**previous, "inheritedFrom": base_id})
