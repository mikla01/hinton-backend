from urllib.parse import quote

from rest_framework import serializers

from .models import ActionItem, Appointment


def build_gmail_url(email_obj) -> str:
    if not email_obj or not getattr(email_obj, "message_id", ""):
        return ""
    mid = email_obj.message_id.strip()
    if mid.startswith("uid-"):
        subj = (email_obj.subject or "").strip()
        return f"https://mail.google.com/mail/u/0/#search/{quote(subj)}" if subj else ""
    clean = mid.strip("<>")
    return f"https://mail.google.com/mail/u/0/#search/{quote(f'rfc822msgid:{clean}')}"


class ActionItemSerializer(serializers.ModelSerializer):
    source_email_subject = serializers.CharField(source="source_email.subject", read_only=True, default="")
    source_email_sender = serializers.CharField(source="source_email.sender", read_only=True, default="")
    source_email_received_at = serializers.DateTimeField(source="source_email.received_at", read_only=True, default=None)
    source_email_summary = serializers.CharField(source="source_email.ai_summary", read_only=True, default="")
    source_email_snippet = serializers.CharField(source="source_email.snippet", read_only=True, default="")
    source_email_has_pdf = serializers.BooleanField(source="source_email.has_pdf", read_only=True, default=False)
    source_email_gmail_url = serializers.SerializerMethodField()
    source_document_title = serializers.CharField(source="source_document.title", read_only=True, default="")

    class Meta:
        model = ActionItem
        fields = [
            "id",
            "title",
            "notes",
            "due_date",
            "snoozed_until",
            "priority",
            "status",
            "waiting_on",
            "source_kind",
            "source_email",
            "source_email_subject",
            "source_email_sender",
            "source_email_received_at",
            "source_email_summary",
            "source_email_snippet",
            "source_email_has_pdf",
            "source_email_gmail_url",
            "source_document",
            "source_document_title",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "completed_at", "created_at", "updated_at"]

    def get_source_email_gmail_url(self, obj: ActionItem) -> str:
        return build_gmail_url(obj.source_email)


class AppointmentSerializer(serializers.ModelSerializer):
    source_email_subject = serializers.CharField(source="source_email.subject", read_only=True, default="")
    source_email_sender = serializers.CharField(source="source_email.sender", read_only=True, default="")
    source_email_received_at = serializers.DateTimeField(source="source_email.received_at", read_only=True, default=None)
    source_email_summary = serializers.CharField(source="source_email.ai_summary", read_only=True, default="")
    source_email_gmail_url = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id",
            "title",
            "provider",
            "category",
            "starts_at",
            "location",
            "prep_notes",
            "status",
            "source_email",
            "source_email_subject",
            "source_email_sender",
            "source_email_received_at",
            "source_email_summary",
            "source_email_gmail_url",
            "reminder_sent_24h",
            "created_at",
        ]
        read_only_fields = ["id", "reminder_sent_24h", "created_at"]

    def get_source_email_gmail_url(self, obj: Appointment) -> str:
        return build_gmail_url(obj.source_email)
