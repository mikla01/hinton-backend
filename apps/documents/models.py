from __future__ import annotations

import os
from django.conf import settings
from django.db import models


def _user_doc_path(instance, filename: str) -> str:
    safe = os.path.basename(filename or "document.pdf")
    return f"user_{instance.user_id}/docs/{safe}"


class AnalyzedDocument(models.Model):
    class DocKind(models.TextChoices):
        MEDICAL_LAB = "MEDICAL_LAB", "Medical Lab Result"
        MEDICAL_ORDER = "MEDICAL_ORDER", "Medical Order / Prescription"
        APPOINTMENT = "APPOINTMENT", "Appointment Confirmation"
        CONTRACT = "CONTRACT", "Contract / Official Document"
        GENERAL = "GENERAL", "General Trusted PDF"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=240)
    source_label = models.CharField(max_length=160, blank=True, default="")
    doc_kind = models.CharField(max_length=24, choices=DocKind.choices, default=DocKind.GENERAL)
    file = models.FileField(upload_to=_user_doc_path, null=True, blank=True)
    file_name = models.CharField(max_length=255, blank=True, default="")
    summary = models.TextField(blank=True, default="")
    doctor_questions = models.JSONField(default=list, blank=True)
    extracted_json = models.JSONField(default=dict, blank=True)
    pii_redacted = models.BooleanField(default=True)
    verified = models.BooleanField(default=False)
    obsidian_path = models.CharField(max_length=300, blank=True, default="")
    obsidian_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class BiomarkerReading(models.Model):
    class Flag(models.TextChoices):
        LOW = "LOW", "Low"
        NORMAL = "NORMAL", "Normal"
        HIGH = "HIGH", "High"
        UNKNOWN = "UNKNOWN", "Unknown"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="biomarkers")
    document = models.ForeignKey(AnalyzedDocument, on_delete=models.CASCADE, related_name="biomarkers")
    name = models.CharField(max_length=160)
    value_raw = models.CharField(max_length=80)
    value_num = models.FloatField(null=True, blank=True)
    unit = models.CharField(max_length=40, blank=True, default="")
    reference_range = models.CharField(max_length=120, blank=True, default="")
    flag = models.CharField(max_length=12, choices=Flag.choices, default=Flag.UNKNOWN)
    measured_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-measured_date", "-id"]
