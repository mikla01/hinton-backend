from datetime import timedelta
import secrets

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Invitation, User
from .serializers import AcceptInviteSerializer, InvitationSerializer, UserSerializer


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        ser = UserSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


class ApiTokenView(APIView):
    """Per-user DRF token used to link the user's own Telegram chat via /vincular_hinton."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        token, _ = Token.objects.get_or_create(user=request.user)
        return Response({"token": token.key})

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        token = Token.objects.create(user=request.user)
        return Response({"token": token.key}, status=status.HTTP_201_CREATED)


class InvitationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def _can(self, user: User) -> bool:
        return bool(user.can_invite or user.is_superuser or user.invite_role == User.InviteRole.OWNER)

    def get(self, request):
        if not self._can(request.user):
            return Response([], status=status.HTTP_200_OK)
        qs = Invitation.objects.filter(invited_by=request.user)
        if request.user.is_superuser or request.user.invite_role == User.InviteRole.OWNER:
            qs = Invitation.objects.all()
        return Response(InvitationSerializer(qs, many=True).data)

    def post(self, request):
        if not self._can(request.user):
            return Response({"detail": "No tienes permiso para invitar."}, status=status.HTTP_403_FORBIDDEN)
        email = (request.data.get("email") or "").strip().lower()
        if not email:
            return Response({"email": ["Correo requerido."]}, status=status.HTTP_400_BAD_REQUEST)
        inv = Invitation.objects.create(invited_by=request.user, email=email)
        link = f"{settings.FRONTEND_URL}/invite?token={inv.token}"
        return Response(
            {
                "id": inv.id,
                "email": inv.email,
                "link": link,
                "expires_at": inv.expires_at,
            },
            status=status.HTTP_201_CREATED,
        )


class InvitationRevokeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk: int):
        inv = Invitation.objects.filter(pk=pk).first()
        if not inv or (inv.invited_by_id != request.user.id and not request.user.is_superuser):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        inv.status = Invitation.Status.REVOKED
        inv.save(update_fields=["status"])
        return Response({"ok": True})


class InvitationResendView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk: int):
        inv = Invitation.objects.filter(pk=pk).first()
        if not inv or (inv.invited_by_id != request.user.id and not request.user.is_superuser):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        inv.token = secrets.token_urlsafe(32)
        inv.status = Invitation.Status.PENDING
        inv.expires_at = timezone.now() + timedelta(days=15)
        inv.save(update_fields=["token", "status", "expires_at"])
        return Response(
            {
                "id": inv.id,
                "email": inv.email,
                "link": f"{settings.FRONTEND_URL}/invite?token={inv.token}",
                "expires_at": inv.expires_at,
            }
        )


class InvitationInspectView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        token = (request.query_params.get("token") or "").strip()
        inv = Invitation.objects.filter(token=token).first()
        if not inv or inv.effective_status != Invitation.Status.PENDING:
            return Response({"valid": False}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "valid": True,
                "email": inv.email,
                "invited_by": inv.invited_by.first_name or inv.invited_by.username,
            }
        )


class InvitationAcceptView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = AcceptInviteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        inv = Invitation.objects.filter(token=ser.validated_data["token"]).first()
        if not inv or inv.effective_status != Invitation.Status.PENDING:
            return Response({"detail": "Invitación inválida o vencida."}, status=status.HTTP_400_BAD_REQUEST)
        user = User.objects.create_user(
            username=ser.validated_data["username"],
            email=inv.email,
            first_name=ser.validated_data.get("first_name", ""),
            password=ser.validated_data["password"],
        )
        inv.status = Invitation.Status.ACCEPTED
        inv.accepted_by = user
        inv.accepted_at = timezone.now()
        inv.save(update_fields=["status", "accepted_by", "accepted_at"])
        return Response({"ok": True, "username": user.username}, status=status.HTTP_201_CREATED)
