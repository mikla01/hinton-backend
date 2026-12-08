from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from apps.common.crypto import encrypt_secret
from .models import Invitation, User


class UserSerializer(serializers.ModelSerializer):
    national_id = serializers.CharField(write_only=True, required=False, allow_blank=True)
    has_national_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "language",
            "timezone_name",
            "session_timeout_minutes",
            "pii_redaction_enabled",
            "has_national_id",
            "national_id",
            "ignore_finance_emails",
            "telegram_alerts_enabled",
            "consent_sensitive_health",
            "consent_sensitive_at",
            "invite_role",
            "can_invite",
        ]
        read_only_fields = [
            "id",
            "username",
            "consent_sensitive_at",
            "invite_role",
            "can_invite",
            "has_national_id",
        ]

    def get_has_national_id(self, obj: User) -> bool:
        return bool(obj.national_id_encrypted)

    def update(self, instance: User, validated_data):
        nat_id = validated_data.pop("national_id", None)
        if nat_id is not None:
            instance.national_id_encrypted = encrypt_secret(nat_id.strip()) if nat_id.strip() else ""
        if validated_data.get("consent_sensitive_health") and not instance.consent_sensitive_health:
            instance.consent_sensitive_at = timezone.now()
        return super().update(instance, validated_data)


class InvitationSerializer(serializers.ModelSerializer):
    status = serializers.CharField(source="effective_status", read_only=True)
    invited_by_name = serializers.SerializerMethodField()
    accepted_username = serializers.SerializerMethodField()

    class Meta:
        model = Invitation
        fields = [
            "id",
            "email",
            "status",
            "expires_at",
            "accepted_at",
            "invited_by_name",
            "accepted_username",
            "created_at",
        ]

    def get_invited_by_name(self, obj: Invitation) -> str:
        return obj.invited_by.first_name or obj.invited_by.username

    def get_accepted_username(self, obj: Invitation) -> str:
        return obj.accepted_by.username if obj.accepted_by else ""


class AcceptInviteSerializer(serializers.Serializer):
    token = serializers.CharField()
    username = serializers.CharField(max_length=150)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True)

    def validate_username(self, value: str) -> str:
        cleaned = value.strip()
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("Este nombre de usuario ya existe.")
        return cleaned

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value
