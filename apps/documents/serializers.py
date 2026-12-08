from rest_framework import serializers

from .models import AnalyzedDocument, BiomarkerReading


class BiomarkerReadingSerializer(serializers.ModelSerializer):
    class Meta:
        model = BiomarkerReading
        fields = [
            "id",
            "document",
            "name",
            "value_raw",
            "value_num",
            "unit",
            "reference_range",
            "flag",
            "measured_date",
        ]
        read_only_fields = ["id", "document"]


class AnalyzedDocumentSerializer(serializers.ModelSerializer):
    biomarkers = BiomarkerReadingSerializer(many=True, read_only=True)

    class Meta:
        model = AnalyzedDocument
        fields = [
            "id",
            "title",
            "source_label",
            "doc_kind",
            "file_name",
            "summary",
            "doctor_questions",
            "pii_redacted",
            "verified",
            "obsidian_path",
            "obsidian_synced_at",
            "biomarkers",
            "created_at",
        ]
        read_only_fields = ["id", "file_name", "pii_redacted", "obsidian_synced_at", "created_at"]
