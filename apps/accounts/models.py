from __future__ import annotations

import secrets
from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Language(models.TextChoices):
        ES = "es", "Español"
        EN = "en", "English"

    class InviteRole(models.TextChoices):
        OWNER = "OWNER", "Owner"
        MEMBER = "MEMBER", "Member"

    language = models.CharField(max_length=5, choices=Language.choices, default=Language.ES)
    timezone_name = models.CharField(max_length=64, default="America/Bogota")
    session_timeout_minutes = models.PositiveSmallIntegerField(default=30)

    # Privacy & Colombian Ley 1581 sensitive-data safeguards
    pii_redaction_enabled = models.BooleanField(default=True)
    national_id_encrypted = models.TextField(blank=True, default="")
    ignore_finance_emails = models.BooleanField(default=True)
    telegram_alerts_enabled = models.BooleanField(default=True)
    consent_sensitive_health = models.BooleanField(default=False)
    consent_sensitive_at = models.DateTimeField(null=True, blank=True)

    # Closed invite-only multi-tenant access (matching SMITH)
    invite_role = models.CharField(max_length=12, choices=InviteRole.choices, default=InviteRole.MEMBER)
    can_invite = models.BooleanField(default=False)


def _default_expiry():
    return timezone.now() + timedelta(days=15)


def _default_token():
    return secrets.token_urlsafe(32)


class Invitation(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        EXPIRED = "EXPIRED", "Expired"
        REVOKED = "REVOKED", "Revoked"

    invited_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_invitations")
    email = models.EmailField()
    token = models.CharField(max_length=64, unique=True, default=_default_token)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField(default=_default_expiry)
    accepted_by = models.OneToOneField(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="accepted_invitation"
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def effective_status(self) -> str:
        if self.status == self.Status.PENDING and self.expires_at < timezone.now():
            return self.Status.EXPIRED
        return self.status
