"""PDF unlocking, OCR fallback, PII scrubbing, and structured LLM pre-analysis via Hermes."""
from __future__ import annotations

import io
import logging
from datetime import date, datetime

from django.core.files.base import ContentFile
from pypdf import PdfReader

from apps.common import hermes
from apps.common.pii import scrub_pii
from .models import AnalyzedDocument, BiomarkerReading

logger = logging.getLogger(__name__)

DOC_SYSTEM_PROMPT = """Eres el motor de pre-análisis documental de HINTON (asistente personal privado).
El texto que recibes ya fue anonimizado (PII Scrubber). NUNCA emitas diagnósticos médicos definitivos;
tu objetivo es organizar hechos claros para ayudar al usuario a prepararse o tomar acción.

Devuelve EXCLUSIVAMENTE un JSON válido con esta estructura:
{
  "title": "Título breve y claro del documento",
  "doc_kind": "MEDICAL_LAB | MEDICAL_ORDER | APPOINTMENT | CONTRACT | GENERAL",
  "summary": "Resumen ejecutivo de 2-4 frases en español claro (sin diagnosticar).",
  "measured_date": "YYYY-MM-DD o null",
  "biomarkers": [
    {
      "name": "Nombre del examen/biomarcador",
      "value_raw": "valor tal como aparece",
      "value_num": 123.4,
      "unit": "mg/dL",
      "reference_range": "rango de referencia",
      "flag": "LOW | NORMAL | HIGH | UNKNOWN"
    }
  ],
  "doctor_questions": ["Pregunta concreta 1 para el médico", "Pregunta 2"],
  "suggested_actions": [
    {"title": "Acción sugerida", "due_date": "YYYY-MM-DD o null", "priority": "LOW|MEDIUM|HIGH", "notes": ""}
  ],
  "suggested_appointments": [
    {"title": "Nombre de la cita", "provider": "Entidad/Médico", "starts_at": "YYYY-MM-DDTHH:MM o null", "location": "", "prep_notes": "ej. ayuno 8h"}
  ]
}"""


def extract_pdf_text(raw_bytes: bytes, passwords: list[str] | None = None) -> tuple[str, bool]:
    """Unlock and extract text from a PDF (falls back to OCR when scanned).

    Returns ``(text, unlocked_ok)``.
    """
    reader = PdfReader(io.BytesIO(raw_bytes))
    if reader.is_encrypted:
        unlocked = False
        for pw in passwords or []:
            pw = (pw or "").strip()
            if not pw:
                continue
            try:
                if reader.decrypt(pw):
                    unlocked = True
                    break
            except Exception:
                continue
        if not unlocked:
            return ("", False)

    chunks = []
    for page in reader.pages[:15]:
        try:
            txt = page.extract_text() or ""
            if txt.strip():
                chunks.append(txt.strip())
        except Exception:
            continue

    combined = "\n\n".join(chunks).strip()
    if len(combined) >= 80:
        return (combined, True)

    # OCR fallback for scanned PDFs (first 5 pages)
    try:
        from pdf2image import convert_from_bytes
        import pytesseract

        images = convert_from_bytes(raw_bytes, first_page=1, last_page=5)
        ocr_chunks = [pytesseract.image_to_string(img, lang="spa+eng") for img in images]
        combined = "\n\n".join(c.strip() for c in ocr_chunks if c.strip())
    except Exception as exc:
        logger.info("PDF OCR fallback unavailable/failed: %s", exc)

    return (combined, True)


def _parse_date(raw: str | None) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def analyze_pdf_document(
    user,
    raw_bytes: bytes,
    file_name: str,
    *,
    source_label: str = "",
    passwords: list[str] | None = None,
    source_email=None,
) -> tuple[AnalyzedDocument | None, dict]:
    """Unlock, scrub PII, analyze via Hermes LLM, persist Document + Biomarkers + proposed items."""
    from apps.actions.models import ActionItem, Appointment

    text, unlocked = extract_pdf_text(raw_bytes, passwords=passwords)
    if not unlocked:
        return (None, {"error": "pdf_locked"})

    scrubbed = scrub_pii(text[:18000], user=user)
    ai = hermes.call_llm_json(
        DOC_SYSTEM_PROMPT,
        f"Archivo: {file_name}\nOrigen: {source_label or 'Carga manual'}\n\nContenido:\n{scrubbed}",
        max_tokens=2800,
    ) or {}

    valid_kinds = {c[0] for c in AnalyzedDocument.DocKind.choices}
    doc_kind = ai.get("doc_kind") if ai.get("doc_kind") in valid_kinds else AnalyzedDocument.DocKind.GENERAL

    doc = AnalyzedDocument.objects.create(
        user=user,
        title=(ai.get("title") or file_name or "Documento")[:240],
        source_label=source_label[:160],
        doc_kind=doc_kind,
        file_name=file_name[:255],
        summary=str(ai.get("summary") or "").strip(),
        doctor_questions=ai.get("doctor_questions") if isinstance(ai.get("doctor_questions"), list) else [],
        extracted_json=ai,
        pii_redacted=bool(getattr(user, "pii_redaction_enabled", True)),
    )
    doc.file.save(file_name or f"doc_{doc.id}.pdf", ContentFile(raw_bytes), save=True)

    measured = _parse_date(ai.get("measured_date"))
    valid_flags = {c[0] for c in BiomarkerReading.Flag.choices}
    created_markers = 0
    for bm in ai.get("biomarkers") or []:
        if not isinstance(bm, dict) or not bm.get("name"):
            continue
        val_num = bm.get("value_num")
        try:
            val_num = float(val_num) if val_num is not None else None
        except (TypeError, ValueError):
            val_num = None
        flag = bm.get("flag") if bm.get("flag") in valid_flags else BiomarkerReading.Flag.UNKNOWN
        BiomarkerReading.objects.create(
            user=user,
            document=doc,
            name=str(bm["name"])[:160],
            value_raw=str(bm.get("value_raw") or "")[:80],
            value_num=val_num,
            unit=str(bm.get("unit") or "")[:40],
            reference_range=str(bm.get("reference_range") or "")[:120],
            flag=flag,
            measured_date=measured,
        )
        created_markers += 1

    created_actions = []
    for act in ai.get("suggested_actions") or []:
        if not isinstance(act, dict) or not act.get("title"):
            continue
        prio = act.get("priority") if act.get("priority") in ("LOW", "MEDIUM", "HIGH") else "MEDIUM"
        created_actions.append(
            ActionItem.objects.create(
                user=user,
                title=str(act["title"])[:240],
                notes=str(act.get("notes") or ""),
                due_date=_parse_date(act.get("due_date")),
                priority=prio,
                status=ActionItem.Status.PROPOSED,
                source_kind=ActionItem.SourceKind.DOCUMENT,
                source_document=doc,
                source_email=source_email,
            )
        )

    created_appts = []
    for ap in ai.get("suggested_appointments") or []:
        if not isinstance(ap, dict) or not ap.get("title") or not ap.get("starts_at"):
            continue
        try:
            dt = datetime.fromisoformat(str(ap["starts_at"]).replace("Z", "+00:00"))
        except ValueError:
            continue
        created_appts.append(
            Appointment.objects.create(
                user=user,
                title=str(ap["title"])[:240],
                provider=str(ap.get("provider") or source_label)[:160],
                category=Appointment.Category.MEDICAL if doc_kind in ("MEDICAL_LAB", "MEDICAL_ORDER") else Appointment.Category.OTHER,
                starts_at=dt,
                location=str(ap.get("location") or "")[:240],
                prep_notes=str(ap.get("prep_notes") or ""),
                status=Appointment.Status.PROPOSED,
                source_email=source_email,
            )
        )

    return (
        doc,
        {
            "biomarkers": created_markers,
            "actions": len(created_actions),
            "appointments": len(created_appts),
        },
    )
