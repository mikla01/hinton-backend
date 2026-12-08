"""PII Scrubber — strips personal identifiers before text is sent to any LLM.

Protects sensitive Colombian health and personal data (Ley 1581 de 2012, Art. 5)
by replacing the user's name, national ID (cédula), emails, phone numbers, and
explicit ID labels with neutral placeholders.
"""
from __future__ import annotations

import re

from .crypto import decrypt_secret

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CO_PHONE_RE = re.compile(r"(?:\+?57[\s.-]?)?(?:3\d{2}[\s.-]?\d{3}[\s.-]?\d{4})")
_CC_LABELED_RE = re.compile(
    r"\b(?:C\.?C\.?|C[eé]dula|Identificaci[oó]n|Documento|Historia\s*Cl[ií]nica|Paciente\s*ID)\s*[:#.-]?\s*([0-9][0-9.\s-]{5,14})\b",
    re.IGNORECASE,
)


def scrub_pii(text: str, *, user=None) -> str:
    """Return ``text`` with personal identifiers replaced by placeholders."""
    if not text:
        return ""
    if user is not None and not getattr(user, "pii_redaction_enabled", True):
        return text

    out = text

    if user is not None:
        # Mask user's national ID / cédula if configured
        nat_id = decrypt_secret(getattr(user, "national_id_encrypted", "") or "").strip()
        if nat_id and len(nat_id) >= 5:
            digits = re.sub(r"\D", "", nat_id)
            if digits:
                # Match plain digits or dot-separated Colombian format (e.g. 1.020.345.678)
                fuzzy = r"[.\s-]*".join(list(digits))
                out = re.sub(fuzzy, "[ID_NUMBER]", out)
        # Mask user's full name / first & last name
        full_name = f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip()
        for token in [full_name, getattr(user, "first_name", "").strip(), getattr(user, "last_name", "").strip()]:
            if len(token) >= 3:
                out = re.sub(re.escape(token), "[USER_NAME]", out, flags=re.IGNORECASE)
        if getattr(user, "email", ""):
            out = re.sub(re.escape(user.email), "[USER_EMAIL]", out, flags=re.IGNORECASE)

    out = _CC_LABELED_RE.sub(lambda m: m.group(0).replace(m.group(1), "[ID_NUMBER]"), out)
    out = _EMAIL_RE.sub("[EMAIL]", out)
    out = _CO_PHONE_RE.sub("[PHONE]", out)
    return out
