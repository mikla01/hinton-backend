"""Inbound API called by Hermes on behalf of the user's linked Telegram chat."""
from datetime import date, timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.actions.models import ActionItem, Appointment


class SummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        now = timezone.now()
        proposed = (
            ActionItem.objects.filter(user=user, status=ActionItem.Status.PROPOSED).count()
            + Appointment.objects.filter(user=user, status=Appointment.Status.PROPOSED).count()
        )
        open_actions = [
            {"id": a.id, "title": a.title, "due_date": a.due_date.isoformat() if a.due_date else None}
            for a in ActionItem.objects.filter(user=user, status=ActionItem.Status.OPEN)[:8]
        ]
        upcoming = [
            {
                "id": ap.id,
                "title": ap.title,
                "starts_at": ap.starts_at.isoformat(),
                "starts_at_display": timezone.localtime(ap.starts_at).strftime("%d/%m %H:%M"),
                "prep_notes": ap.prep_notes,
            }
            for ap in Appointment.objects.filter(
                user=user, status=Appointment.Status.CONFIRMED, starts_at__gte=now
            )[:6]
        ]
        return Response(
            {
                "proposed_count": proposed,
                "open_actions": open_actions,
                "upcoming_appointments": upcoming,
            }
        )


class ActionOpView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk: int, op: str):
        item = ActionItem.objects.filter(pk=pk, user=request.user).first()
        if not item:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if op == "approve":
            item.status = ActionItem.Status.OPEN
            item.save(update_fields=["status", "updated_at"])
        elif op == "done":
            item.status = ActionItem.Status.DONE
            item.completed_at = timezone.now()
            item.save(update_fields=["status", "completed_at", "updated_at"])
        elif op == "snooze":
            days = max(1, min(int(request.data.get("days", 1)), 30))
            item.due_date = (item.due_date or date.today()) + timedelta(days=days)
            item.snoozed_until = item.due_date
            if item.status == ActionItem.Status.PROPOSED:
                item.status = ActionItem.Status.OPEN
            item.save(update_fields=["due_date", "snoozed_until", "status", "updated_at"])
        elif op == "dismiss":
            item.status = ActionItem.Status.DISMISSED
            item.save(update_fields=["status", "updated_at"])
        else:
            return Response({"detail": "Unsupported op."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"ok": True, "status": item.status})


class AppointmentOpView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk: int, op: str):
        ap = Appointment.objects.filter(pk=pk, user=request.user).first()
        if not ap:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if op == "confirm":
            ap.status = Appointment.Status.CONFIRMED
        elif op == "dismiss":
            ap.status = Appointment.Status.CANCELLED
        else:
            return Response({"detail": "Unsupported op."}, status=status.HTTP_400_BAD_REQUEST)
        ap.save(update_fields=["status"])
        return Response({"ok": True, "status": ap.status})
