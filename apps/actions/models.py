from django.conf import settings
from django.db import models


class ActionItem(models.Model):
    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"

    class Status(models.TextChoices):
        PROPOSED = "PROPOSED", "Proposed"
        OPEN = "OPEN", "Open"
        SNOOZED = "SNOOZED", "Snoozed"
        DONE = "DONE", "Done"
        DISMISSED = "DISMISSED", "Dismissed"

    class SourceKind(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        EMAIL = "EMAIL", "Email"
        DOCUMENT = "DOCUMENT", "Document"
        MOBILE = "MOBILE", "Mobile"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="action_items")
    title = models.CharField(max_length=240)
    notes = models.TextField(blank=True, default="")
    due_date = models.DateField(null=True, blank=True)
    snoozed_until = models.DateField(null=True, blank=True)
    priority = models.CharField(max_length=12, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    waiting_on = models.CharField(max_length=160, blank=True, default="")
    source_kind = models.CharField(max_length=16, choices=SourceKind.choices, default=SourceKind.MANUAL)
    source_email = models.ForeignKey("mail.EmailRecord", null=True, blank=True, on_delete=models.SET_NULL)
    source_document = models.ForeignKey("documents.AnalyzedDocument", null=True, blank=True, on_delete=models.SET_NULL)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "-priority", "-created_at"]


class Appointment(models.Model):
    class Category(models.TextChoices):
        MEDICAL = "MEDICAL", "Medical"
        LAB = "LAB", "Lab Test"
        PERSONAL = "PERSONAL", "Personal"
        WORK = "WORK", "Work"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PROPOSED = "PROPOSED", "Proposed"
        CONFIRMED = "CONFIRMED", "Confirmed"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appointments")
    title = models.CharField(max_length=240)
    provider = models.CharField(max_length=160, blank=True, default="")
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.MEDICAL)
    starts_at = models.DateTimeField()
    location = models.CharField(max_length=240, blank=True, default="")
    prep_notes = models.TextField(blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.CONFIRMED)
    source_email = models.ForeignKey("mail.EmailRecord", null=True, blank=True, on_delete=models.SET_NULL)
    reminder_sent_24h = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]
