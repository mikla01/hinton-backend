from django.conf import settings
from django.db import models


class MailboxConnection(models.Model):
    class Status(models.TextChoices):
        NEVER = "NEVER", "Never checked"
        OK = "OK", "OK"
        ERROR = "ERROR", "Error"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mailboxes")
    name = models.CharField(max_length=120, default="Gmail personal")
    imap_host = models.CharField(max_length=160, default="imap.gmail.com")
    imap_port = models.PositiveIntegerField(default=993)
    username = models.EmailField()
    password_encrypted = models.TextField(blank=True, default="")
    folder = models.CharField(max_length=120, blank=True, default="INBOX")
    search_days = models.PositiveSmallIntegerField(default=7)
    pdf_passwords_encrypted = models.TextField(blank=True, default="")
    uid_cursor = models.BigIntegerField(default=0)
    active = models.BooleanField(default=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEVER)
    last_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class TrustedSource(models.Model):
    class Kind(models.TextChoices):
        MEDICAL_LAB = "MEDICAL_LAB", "Medical Lab"
        DOCTOR = "DOCTOR", "Doctor / Clinic"
        EPS = "EPS", "EPS / Insurance"
        VIP_PERSON = "VIP_PERSON", "Important Person"
        SCHOOL = "SCHOOL", "School / Education"
        GOVERNMENT = "GOVERNMENT", "Government / Legal"
        OTHER = "OTHER", "Other"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trusted_sources")
    name = models.CharField(max_length=140)
    email_or_domain = models.CharField(max_length=160)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.VIP_PERSON)
    auto_analyze_pdf = models.BooleanField(default=True)
    notes = models.CharField(max_length=240, blank=True, default="")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]


class EmailRecord(models.Model):
    class Classification(models.TextChoices):
        PERSON_EMAIL = "PERSON_EMAIL", "Person Email"
        APPOINTMENT = "APPOINTMENT", "Appointment"
        MEDICAL_LAB = "MEDICAL_LAB", "Medical / Lab"
        ACTION_REQUIRED = "ACTION_REQUIRED", "Action Required"
        FYI_IMPORTANT = "FYI_IMPORTANT", "Important FYI"
        NOISE = "NOISE", "Noise"

    class ReviewStatus(models.TextChoices):
        NEW = "NEW", "New"
        REVIEWED = "REVIEWED", "Reviewed"
        ARCHIVED = "ARCHIVED", "Archived"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="emails")
    mailbox = models.ForeignKey(MailboxConnection, null=True, blank=True, on_delete=models.SET_NULL, related_name="emails")
    trusted_source = models.ForeignKey(TrustedSource, null=True, blank=True, on_delete=models.SET_NULL)
    message_id = models.CharField(max_length=255, db_index=True)
    sender = models.CharField(max_length=240)
    subject = models.CharField(max_length=300, blank=True, default="")
    received_at = models.DateTimeField()
    snippet = models.TextField(blank=True, default="")
    classification = models.CharField(max_length=24, choices=Classification.choices, default=Classification.FYI_IMPORTANT)
    ai_summary = models.TextField(blank=True, default="")
    needs_reply = models.BooleanField(default=False)
    waiting_on = models.CharField(max_length=160, blank=True, default="")
    has_pdf = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=ReviewStatus.choices, default=ReviewStatus.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]
        unique_together = [("user", "message_id")]
