from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.common import hermes
from .models import Appointment


@shared_task
def send_upcoming_appointment_alerts() -> dict:
    """Alert users via Hermes 24h before confirmed appointments (with prep notes)."""
    now = timezone.now()
    horizon = now + timedelta(hours=24)
    qs = Appointment.objects.select_related("user").filter(
        status=Appointment.Status.CONFIRMED,
        reminder_sent_24h=False,
        starts_at__gte=now,
        starts_at__lte=horizon,
    )
    sent = 0
    for ap in qs:
        if ap.user.telegram_alerts_enabled:
            local_dt = timezone.localtime(ap.starts_at)
            lines = [f"📅 {ap.title}", f"🕒 {local_dt.strftime('%d/%m/%Y %H:%M')}"]
            if ap.provider:
                lines.append(f"👤 {ap.provider}")
            if ap.location:
                lines.append(f"📍 {ap.location}")
            if ap.prep_notes:
                lines.append(f"📝 Preparación: {ap.prep_notes}")
            hermes.send_alert(ap.user_id, "Cita en las próximas 24 horas", "\n".join(lines))
            sent += 1
        ap.reminder_sent_24h = True
        ap.save(update_fields=["reminder_sent_24h"])
    return {"alerts_sent": sent}
