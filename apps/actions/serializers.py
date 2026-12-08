from rest_framework import serializers

from .models import ActionItem, Appointment


class ActionItemSerializer(serializers.ModelSerializer):
    source_email_subject = serializers.CharField(source="source_email.subject", read_only=True, default="")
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
            "source_document",
            "source_document_title",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "completed_at", "created_at", "updated_at"]


class AppointmentSerializer(serializers.ModelSerializer):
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
            "reminder_sent_24h",
            "created_at",
        ]
        read_only_fields = ["id", "reminder_sent_24h", "created_at"]
