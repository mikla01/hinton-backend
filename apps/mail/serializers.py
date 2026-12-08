from urllib.parse import quote

from rest_framework import serializers

from apps.common.crypto import encrypt_secret
from .models import EmailRecord, MailboxConnection, TrustedSource


class MailboxConnectionSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    pdf_passwords = serializers.CharField(write_only=True, required=False, allow_blank=True)
    has_password = serializers.SerializerMethodField()
    has_pdf_passwords = serializers.SerializerMethodField()

    class Meta:
        model = MailboxConnection
        fields = [
            "id",
            "name",
            "imap_host",
            "imap_port",
            "username",
            "password",
            "has_password",
            "folder",
            "search_days",
            "pdf_passwords",
            "has_pdf_passwords",
            "active",
            "last_checked_at",
            "last_status",
            "last_error",
            "created_at",
        ]
        read_only_fields = ["id", "last_checked_at", "last_status", "last_error", "created_at"]

    def get_has_password(self, obj: MailboxConnection) -> bool:
        return bool(obj.password_encrypted)

    def get_has_pdf_passwords(self, obj: MailboxConnection) -> bool:
        return bool(obj.pdf_passwords_encrypted)

    def create(self, validated_data):
        pw = validated_data.pop("password", "")
        pdf_pws = validated_data.pop("pdf_passwords", "")
        obj = super().create(validated_data)
        if pw:
            obj.password_encrypted = encrypt_secret(pw)
        if pdf_pws:
            obj.pdf_passwords_encrypted = encrypt_secret(pdf_pws)
        obj.save(update_fields=["password_encrypted", "pdf_passwords_encrypted"])
        return obj

    def update(self, instance: MailboxConnection, validated_data):
        pw = validated_data.pop("password", None)
        pdf_pws = validated_data.pop("pdf_passwords", None)
        obj = super().update(instance, validated_data)
        updates = []
        if pw:
            obj.password_encrypted = encrypt_secret(pw)
            updates.append("password_encrypted")
        if pdf_pws is not None and pdf_pws != "":
            obj.pdf_passwords_encrypted = encrypt_secret(pdf_pws)
            updates.append("pdf_passwords_encrypted")
        if updates:
            obj.save(update_fields=updates)
        return obj


class TrustedSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = TrustedSource
        fields = [
            "id",
            "name",
            "email_or_domain",
            "kind",
            "auto_analyze_pdf",
            "notes",
            "active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class EmailRecordSerializer(serializers.ModelSerializer):
    trusted_source_name = serializers.CharField(source="trusted_source.name", read_only=True, default="")
    gmail_url = serializers.SerializerMethodField()

    class Meta:
        model = EmailRecord
        fields = [
            "id",
            "sender",
            "subject",
            "received_at",
            "snippet",
            "classification",
            "ai_summary",
            "needs_reply",
            "waiting_on",
            "has_pdf",
            "status",
            "trusted_source",
            "trusted_source_name",
            "gmail_url",
            "created_at",
        ]
        read_only_fields = ["id", "sender", "subject", "received_at", "snippet", "created_at"]

    def get_gmail_url(self, obj: EmailRecord) -> str:
        mid = (obj.message_id or "").strip()
        if not mid:
            return ""
        if mid.startswith("uid-"):
            subj = (obj.subject or "").strip()
            return f"https://mail.google.com/mail/u/0/#search/{quote(subj)}" if subj else ""
        clean = mid.strip("<>")
        return f"https://mail.google.com/mail/u/0/#search/{quote(f'rfc822msgid:{clean}')}"
