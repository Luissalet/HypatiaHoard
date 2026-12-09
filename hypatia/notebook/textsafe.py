"""Text that SQLite can always store and FTS can always index.

Python strings may hold code points that have no UTF-8 form: lone UTF-16 surrogates (U+D800-U+DFFF). PDF text
layers produce them when a font maps a glyph to half of a surrogate pair, JSON can carry them as escapes, and an
INSERT of such a string raises ``UnicodeEncodeError``. Every text the notebook writes goes through
:func:`safe_text` first:

* two halves side by side are rebuilt into the character they encode; a half on its own becomes U+FFFD;
* C0 controls other than tab and line feed, DEL and C1 controls are removed; ``\\r\\n`` and ``\\r`` become ``\\n``;
* the result is NFC, the form the query side already uses (``query_embed.normalize``), so stored text and
  queries compare alike.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Iterable, Optional

__all__ = ["REPLACEMENT", "safe_text", "safe_json", "safe_values", "has_unsafe"]

REPLACEMENT = "\ufffd"
_SURROGATE = re.compile("[\ud800-\udfff]")
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def has_unsafe(text: str) -> bool:
    """True when ``text`` holds a surrogate or a control character that :func:`safe_text` would change."""
    return bool(_SURROGATE.search(text) or _CONTROL.search(text) or "\r" in text)


def safe_text(value: Any) -> Optional[str]:
    """``value`` as text that encodes to UTF-8 (``None`` stays ``None``); see the module docstring."""
    if value is None:
        return None
    s = value if isinstance(value, str) else str(value)
    if _SURROGATE.search(s):
        # UTF-16 round trip: a valid high+low pair decodes to its character, any other half to U+FFFD.
        s = s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    if "\r" in s:
        s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = _CONTROL.sub("", s)
    return s if s.isascii() else unicodedata.normalize("NFC", s)


def safe_json(value: Any) -> str:
    """``json.dumps`` (readable, not ASCII-escaped) of ``value`` with every string made safe."""
    return safe_text(json.dumps(value, ensure_ascii=False)) or ""


def safe_values(values: Iterable[Any]) -> tuple[Any, ...]:
    """SQL parameters with every ``str`` made safe (numbers, bytes and ``None`` untouched)."""
    return tuple(safe_text(v) if isinstance(v, str) else v for v in values)