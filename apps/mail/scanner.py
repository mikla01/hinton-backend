"""Two-stage IMAP scanner for HINTON (zero-cost deterministic filter -> PII Scrubber -> Hermes LLM)."""
from __future__ import annotations

import email
import imaplib
import logging
import re
from datetime import date, datetime, timedelta
from email.header import decode_header
from email.utils import parsedate_to_datetime

from django.utils import timezone

from apps.common import hermes
from apps.common.crypto import decrypt_secret
from apps.common.pii import scrub_pii
from apps.documents.analyzer import analyze_pdf_document
from .models import EmailRecord, MailboxConnection, TrustedSource

logger = logging.getLogger(__name__)

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# Mutual exclusion with SMITH: skip Colombian bank alerts, statements, and DIAN e-invoices when enabled.
SMITH_FINANCE_TOKENS = (
    "bancolombia", "davivienda", "daviplata", "davibank", "bancodebogota",
    "bbva", "nequi", "@nu.", "nu.com", "colpatria", "scotiabank",
    "avvillas", "itau", "falabella", "bancoagrario", "lulo", "rappipay",
    "pibank", "bancopopular", "banco popular", "placetopay", "dian.gov.co",
    "facturacionelectronica", "tuya.com", "serfinanza", "bancoomeva",
    "cencosud", "pichincha", "credibanco", "redeban", "pse.com.co", "suplus",
)

SMITH_FINANCE_SUBJECTS = (
    "estado de cuenta", "extracto", "tarjeta de credito", "tarjeta de crédito",
    "pago minimo", "pago mínimo", "factura electronica", "factura electrónica",
    "comprobante de pago", "notificacion de compra", "notificación de compra",
    "aviso de transaccion", "aviso de transacción", "visa ", "mastercard",
)

# Short-lived OTP / 2FA / login codes should never create assistant to-do actions.
OTP_KEYWORDS = (
    "codigo de verificacion", "código de verificación",
    "codigo de activacion", "código de activación",
    "codigo de seguridad", "código de seguridad",
    "clave dinamica", "clave dinámica",
    "codigo temporal", "código temporal",
    "verification code", "activation code", "one-time password", "security code",
    "expira en 5 minutos", "expira en 10 minutos", "expires in 5 minutes",
)

BULK_HEADERS = ("List-Unsubscribe", "List-Unsubscribe-Post", "X-Campaign-ID", "X-SFMC-Stack")
NOREPLY_TOKENS = ("no-reply@", "noreply@", "donotreply@", "newsletter@", "marketing@", "promo@", "notifications@")

IMPORTANT_KEYWORDS = (
    "cita", "consulta", "resultado", "laboratorio", "examen", "orden médica", "orden medica",
    "ayuno", "historia clínica", "eps", "colsanitas", "sura", "compensar", "salud",
    "appointment", "lab result", "doctor", "urgente", "vence", "renovar", "colegio", "escuela",
)

EMAIL_TRIAGE_PROMPT = """Eres el asistente de bandeja personal de HINTON. El texto recibido ya fue anonimizado (PII Scrubber).
Analiza este correo personal y responde EXCLUSIVAMENTE con un JSON válido:
{
  "classification": "PERSON_EMAIL | APPOINTMENT | MEDICAL_LAB | ACTION_REQUIRED | FYI_IMPORTANT | NOISE",
  "ai_summary": "Resumen claro y conciso de 1-2 frases en español.",
  "needs_reply": true,
  "waiting_on": "Nombre/entidad si estamos esperando algo de ellos, o cadena vacía",
  "suggested_actions": [
    {"title": "Acción concreta (ej. Descargar resultados de laboratorio)", "due_date": "YYYY-MM-DD o null", "priority": "LOW|MEDIUM|HIGH", "notes": ""}
  ],
  "suggested_appointments": [
    {"title": "Nombre de la cita", "provider": "Médico/Entidad", "category": "MEDICAL|LAB|PERSONAL|WORK|OTHER", "starts_at": "YYYY-MM-DDTHH:MM o null", "location": "", "prep_notes": "ej. Ayuno 8h"}
  ]
}
Reglas estrictas:
- Si es ruido, promoción, newsletter, código OTP / verificación temporal (2FA / activación de billetera) o estado de cuenta/extracto bancario, usa classification=NOISE y listas vacías.
- Solo crea suggested_actions si hay una acción real y útil que el usuario deba hacer después de leer el correo."""


def _decode_hdr(raw: str | None) -> str:
    if not raw:
        return ""
    parts = []
    for chunk, enc in decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def _extract_body_and_pdfs(msg) -> tuple[str, list[tuple[str, bytes]]]:
    plain_chunks: list[str] = []
    html_chunks: list[str] = []
    pdfs: list[tuple[str, bytes]] = []

    for part in msg.walk():
        ctype = (part.get_content_type() or "").lower()
        disp = (part.get("Content-Disposition") or "").lower()
        fname = _decode_hdr(part.get_filename())

        if ctype == "application/pdf" or fname.lower().endswith(".pdf"):
            payload = part.get_payload(decode=True)
            if payload and len(payload) <= 12 * 1024 * 1024:
                pdfs.append((fname or "adjunto.pdf", payload))
            continue

        if "attachment" in disp:
            continue
        if ctype == "text/plain":
            payload = part.get_payload(decode=True)
            if payload:
                plain_chunks.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
        elif ctype == "text/html" and not plain_chunks:
            payload = part.get_payload(decode=True)
            if payload:
                raw_html = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                html_chunks.append(re.sub(r"<[^>]+>", " ", raw_html))

    body = "\n".join(plain_chunks) if plain_chunks else "\n".join(html_chunks)
    body = re.sub(r"\s+", " ", body).strip()
    return body, pdfs


def _match_trusted(sender: str, sources: list[TrustedSource]) -> TrustedSource | None:
    s_low = sender.lower()
    for src in sources:
        token = src.email_or_domain.strip().lower()
        if token and token in s_low:
            return src
    return None


def _passes_stage1(msg, sender: str, subject: str, body: str, has_pdf: bool, trusted: TrustedSource | None, ignore_finance: bool) -> bool:
    """Cheap deterministic gate before spending any LLM tokens."""
    if trusted is not None:
        return True
    s_low = sender.lower()
    subj_low = subject.lower()
    head_low = f"{subj_low} {(body or '')[:400].lower()}"

    # Always drop transient OTP / 2FA / wallet activation codes
    if any(kw in head_low for kw in OTP_KEYWORDS):
        return False

    if ignore_finance:
        if any(tok in s_low for tok in SMITH_FINANCE_TOKENS):
            return False
        if any(kw in subj_low for kw in SMITH_FINANCE_SUBJECTS):
            return False

    # Keep appointment / health / urgent emails even if sent from automated portals
    if any(kw in subj_low for kw in IMPORTANT_KEYWORDS):
        return True

    # Drop obvious marketing/bulk/automated newsletters
    if any(msg.get(h) for h in BULK_HEADERS):
        return False
    if (msg.get("Precedence") or "").lower() in ("bulk", "list", "junk"):
        return False
    if any(tok in s_low for tok in NOREPLY_TOKENS):
        return False

    # Likely a real person email (1:1 conversation)
    return True


def _parse_date(raw: str | None) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def test_mailbox_connection(mb: MailboxConnection) -> dict:
    pw = decrypt_secret(mb.password_encrypted)
    if not pw:
        return {"ok": False, "error": "No hay contraseña guardada."}
    conn = imaplib.IMAP4_SSL(mb.imap_host, mb.imap_port)
    try:
        conn.login(mb.username, pw)
        status_code, data = conn.select(mb.folder or "INBOX", readonly=True)
        if status_code != "OK":
            return {"ok": False, "error": f"No se pudo abrir la carpeta {mb.folder or 'INBOX'}."}
        count = int(data[0].decode()) if data and data[0] else 0
        return {"ok": True, "messages": count, "folder": mb.folder or "INBOX"}
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def scan_mailbox(mb: MailboxConnection, *, max_messages: int = 40) -> dict:
    """Incremental UID scan for one user's mailbox."""
    from apps.actions.models import ActionItem, Appointment

    user = mb.user
    pw = decrypt_secret(mb.password_encrypted)
    if not pw:
        mb.last_status = MailboxConnection.Status.ERROR
        mb.last_error = "Contraseña de aplicación vacía."
        mb.last_checked_at = timezone.now()
        mb.save(update_fields=["last_status", "last_error", "last_checked_at"])
        return {"scanned": 0, "kept": 0, "actions": 0, "appointments": 0, "documents": 0}

    trusted_sources = list(TrustedSource.objects.filter(user=user, active=True))
    pdf_passwords: list[str] = []
    if user.national_id_encrypted:
        nid = decrypt_secret(user.national_id_encrypted)
        if nid:
            pdf_passwords.append(nid)
    for token in decrypt_secret(mb.pdf_passwords_encrypted).split(","):
        if token.strip():
            pdf_passwords.append(token.strip())

    stats = {"scanned": 0, "kept": 0, "actions": 0, "appointments": 0, "documents": 0}
    new_highlights: list[str] = []
    alert_buttons: list[list[dict]] = []

    conn = imaplib.IMAP4_SSL(mb.imap_host, mb.imap_port)
    try:
        conn.login(mb.username, pw)
        conn.select(mb.folder or "INBOX", readonly=True)

        if mb.uid_cursor > 0:
            criteria = f"UID {mb.uid_cursor + 1}:*"
            _, data = conn.uid("SEARCH", None, criteria)
        else:
            since = date.today() - timedelta(days=max(1, mb.search_days))
            since_str = f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}"
            _, data = conn.uid("SEARCH", None, f"(SINCE {since_str})")

        raw_uids = (data[0].decode().split() if data and data[0] else [])
        uids = [int(u) for u in raw_uids if u.isdigit() and int(u) > mb.uid_cursor][-max_messages:]

        max_seen = mb.uid_cursor
        for uid in uids:
            max_seen = max(max_seen, uid)
            stats["scanned"] += 1
            _, msg_data = conn.uid("FETCH", str(uid), "(RFC822)")
            if not msg_data or not msg_data[0] or not isinstance(msg_data[0], tuple):
                continue

            msg = email.message_from_bytes(msg_data[0][1])
            msg_id = (_decode_hdr(msg.get("Message-ID")) or f"uid-{mb.id}-{uid}")[:255]
            if EmailRecord.objects.filter(user=user, message_id=msg_id).exists():
                continue

            sender = _decode_hdr(msg.get("From"))[:240]
            subject = _decode_hdr(msg.get("Subject"))[:300]
            body, pdfs = _extract_body_and_pdfs(msg)
            trusted = _match_trusted(sender, trusted_sources)

            if not _passes_stage1(msg, sender, subject, body, bool(pdfs), trusted, user.ignore_finance_emails):
                continue

            try:
                received_at = parsedate_to_datetime(msg.get("Date"))
                if timezone.is_naive(received_at):
                    received_at = timezone.make_aware(received_at)
            except Exception:
                received_at = timezone.now()

            scrubbed_payload = scrub_pii(
                f"Remitente: {sender}\nFuente confiable: {trusted.name if trusted else 'No'}\n"
                f"Asunto: {subject}\nAdjuntos PDF: {[p[0] for p in pdfs]}\n\nContenido:\n{body[:6000]}",
                user=user,
            )
            ai = hermes.call_llm_json(EMAIL_TRIAGE_PROMPT, scrubbed_payload, max_tokens=1500) or {}
            cls = ai.get("classification")
            valid_cls = {c[0] for c in EmailRecord.Classification.choices}
            if cls == EmailRecord.Classification.NOISE and not trusted:
                continue
            if cls not in valid_cls:
                cls = EmailRecord.Classification.MEDICAL_LAB if (trusted and trusted.kind in ("MEDICAL_LAB", "DOCTOR", "EPS")) else EmailRecord.Classification.PERSON_EMAIL

            rec = EmailRecord.objects.create(
                user=user,
                mailbox=mb,
                trusted_source=trusted,
                message_id=msg_id,
                sender=sender,
                subject=subject,
                received_at=received_at,
                snippet=body[:400],
                classification=cls,
                ai_summary=str(ai.get("ai_summary") or subject)[:1000],
                needs_reply=bool(ai.get("needs_reply")),
                waiting_on=str(ai.get("waiting_on") or "")[:160],
                has_pdf=bool(pdfs),
            )
            stats["kept"] += 1

            for act in ai.get("suggested_actions") or []:
                if not isinstance(act, dict) or not act.get("title"):
                    continue
                prio = act.get("priority") if act.get("priority") in ("LOW", "MEDIUM", "HIGH") else "MEDIUM"
                item = ActionItem.objects.create(
                    user=user,
                    title=str(act["title"])[:240],
                    notes=str(act.get("notes") or ""),
                    due_date=_parse_date(act.get("due_date")),
                    priority=prio,
                    waiting_on=rec.waiting_on,
                    status=ActionItem.Status.PROPOSED,
                    source_kind=ActionItem.SourceKind.EMAIL,
                    source_email=rec,
                )
                stats["actions"] += 1
                if len(new_highlights) < 6:
                    new_highlights.append(f"• Acción: {item.title}")
                    alert_buttons.append([
                        {"label": f"✅ Aprobar #{item.id}", "callback": f"h:action:{item.id}:approve"},
                        {"label": "⏰ +1d", "callback": f"h:action:{item.id}:snooze"},
                        {"label": "🗑️", "callback": f"h:action:{item.id}:dismiss"},
                    ])

            for ap in ai.get("suggested_appointments") or []:
                if not isinstance(ap, dict) or not ap.get("title") or not ap.get("starts_at"):
                    continue
                try:
                    dt = datetime.fromisoformat(str(ap["starts_at"]).replace("Z", "+00:00"))
                    if timezone.is_naive(dt):
                        dt = timezone.make_aware(dt)
                except ValueError:
                    continue
                valid_cats = {c[0] for c in Appointment.Category.choices}
                cat = ap.get("category") if ap.get("category") in valid_cats else Appointment.Category.OTHER
                appt = Appointment.objects.create(
                    user=user,
                    title=str(ap["title"])[:240],
                    provider=str(ap.get("provider") or (trusted.name if trusted else sender))[:160],
                    category=cat,
                    starts_at=dt,
                    location=str(ap.get("location") or "")[:240],
                    prep_notes=str(ap.get("prep_notes") or ""),
                    status=Appointment.Status.PROPOSED,
                    source_email=rec,
                )
                stats["appointments"] += 1
                if len(new_highlights) < 6:
                    new_highlights.append(f"• Cita: {appt.title} ({appt.starts_at.strftime('%d/%m %H:%M')})")
                    alert_buttons.append([
                        {"label": f"📅 Confirmar #{appt.id}", "callback": f"h:appt:{appt.id}:confirm"},
                        {"label": "🗑️ Descartar", "callback": f"h:appt:{appt.id}:dismiss"},
                    ])

            # Auto-analyze PDFs from trusted sources
            if pdfs and trusted and trusted.auto_analyze_pdf:
                for fname, raw_pdf in pdfs[:3]:
                    doc, _meta = analyze_pdf_document(
                        user,
                        raw_pdf,
                        fname,
                        source_label=trusted.name,
                        passwords=pdf_passwords,
                        source_email=rec,
                    )
                    if doc:
                        stats["documents"] += 1
                        if len(new_highlights) < 6:
                            new_highlights.append(f"• PDF analizado: {doc.title}")

        mb.uid_cursor = max_seen
        mb.last_status = MailboxConnection.Status.OK
        mb.last_error = ""
        mb.last_checked_at = timezone.now()
        mb.save(update_fields=["uid_cursor", "last_status", "last_error", "last_checked_at"])

        if new_highlights and user.telegram_alerts_enabled:
            hermes.send_alert(
                user.id,
                "Novedades en tu correo",
                "\n".join(new_highlights),
                buttons=alert_buttons[:4],
            )
    except Exception as exc:
        logger.exception("Mailbox scan failed for %s", mb.id)
        mb.last_status = MailboxConnection.Status.ERROR
        mb.last_error = str(exc)[:500]
        mb.last_checked_at = timezone.now()
        mb.save(update_fields=["last_status", "last_error", "last_checked_at"])
    finally:
        try:
            conn.logout()
        except Exception:
            pass

    return stats
