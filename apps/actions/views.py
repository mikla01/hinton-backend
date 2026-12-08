from datetime import date, timedelta

from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.mixins import TenantViewSetMixin
from apps.documents.models import AnalyzedDocument, BiomarkerReading
from apps.documents.serializers import AnalyzedDocumentSerializer
from apps.mail.models import EmailRecord
from apps.mail.serializers import EmailRecordSerializer
from .models import ActionItem, Appointment
from .serializers import ActionItemSerializer, AppointmentSerializer


class ActionItemViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    queryset = ActionItem.objects.select_related("source_email", "source_document")
    serializer_class = ActionItemSerializer
    filterset_fields = ["status", "priority", "source_kind"]
    search_fields = ["title", "notes", "waiting_on"]

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        item = self.get_object()
        item.status = ActionItem.Status.OPEN
        item.save(update_fields=["status", "updated_at"])
        return Response(ActionItemSerializer(item).data)

    @action(detail=True, methods=["post"])
    def done(self, request, pk=None):
        item = self.get_object()
        item.status = ActionItem.Status.DONE
        item.completed_at = timezone.now()
        item.save(update_fields=["status", "completed_at", "updated_at"])
        return Response(ActionItemSerializer(item).data)

    @action(detail=True, methods=["post"])
    def snooze(self, request, pk=None):
        item = self.get_object()
        days = max(1, min(int(request.data.get("days", 1)), 30))
        base = item.due_date or date.today()
        item.due_date = base + timedelta(days=days)
        item.snoozed_until = item.due_date
        if item.status == ActionItem.Status.PROPOSED:
            item.status = ActionItem.Status.OPEN
        item.save(update_fields=["due_date", "snoozed_until", "status", "updated_at"])
        return Response(ActionItemSerializer(item).data)

    @action(detail=True, methods=["post"])
    def dismiss(self, request, pk=None):
        item = self.get_object()
        item.status = ActionItem.Status.DISMISSED
        item.save(update_fields=["status", "updated_at"])
        return Response(ActionItemSerializer(item).data)


class AppointmentViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    queryset = Appointment.objects.select_related("source_email")
    serializer_class = AppointmentSerializer
    filterset_fields = ["status", "category"]
    search_fields = ["title", "provider", "location", "prep_notes"]

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        ap = self.get_object()
        ap.status = Appointment.Status.CONFIRMED
        ap.save(update_fields=["status"])
        return Response(AppointmentSerializer(ap).data)

    @action(detail=True, methods=["post"])
    def dismiss(self, request, pk=None):
        ap = self.get_object()
        ap.status = Appointment.Status.CANCELLED
        ap.save(update_fields=["status"])
        return Response(AppointmentSerializer(ap).data)


class DashboardSummaryView(APIView):
    """Home command center payload — strictly scoped to request.user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        now = timezone.now()
        today = date.today()

        proposed_actions = ActionItem.objects.filter(user=user, status=ActionItem.Status.PROPOSED)[:10]
        open_actions = ActionItem.objects.filter(user=user, status=ActionItem.Status.OPEN)[:15]
        overdue_count = ActionItem.objects.filter(
            user=user, status=ActionItem.Status.OPEN, due_date__lt=today
        ).count()
        proposed_appts = Appointment.objects.filter(user=user, status=Appointment.Status.PROPOSED)[:6]
        upcoming_appts = Appointment.objects.filter(
            user=user, status=Appointment.Status.CONFIRMED, starts_at__gte=now - timedelta(hours=2)
        )[:8]
        recent_emails = EmailRecord.objects.filter(user=user, status=EmailRecord.ReviewStatus.NEW)[:6]
        recent_docs = AnalyzedDocument.objects.filter(user=user).prefetch_related("biomarkers")[:5]
        flagged_biomarkers = BiomarkerReading.objects.filter(
            user=user, flag__in=[BiomarkerReading.Flag.LOW, BiomarkerReading.Flag.HIGH]
        ).count()

        return Response(
            {
                "counts": {
                    "proposed_actions": ActionItem.objects.filter(user=user, status=ActionItem.Status.PROPOSED).count(),
                    "proposed_appointments": Appointment.objects.filter(user=user, status=Appointment.Status.PROPOSED).count(),
                    "open_actions": ActionItem.objects.filter(user=user, status=ActionItem.Status.OPEN).count(),
                    "overdue_actions": overdue_count,
                    "upcoming_appointments": Appointment.objects.filter(
                        user=user, status=Appointment.Status.CONFIRMED, starts_at__gte=now
                    ).count(),
                    "new_emails": EmailRecord.objects.filter(user=user, status=EmailRecord.ReviewStatus.NEW).count(),
                    "documents": AnalyzedDocument.objects.filter(user=user).count(),
                    "flagged_biomarkers": flagged_biomarkers,
                },
                "proposed_actions": ActionItemSerializer(proposed_actions, many=True).data,
                "open_actions": ActionItemSerializer(open_actions, many=True).data,
                "proposed_appointments": AppointmentSerializer(proposed_appts, many=True).data,
                "upcoming_appointments": AppointmentSerializer(upcoming_appts, many=True).data,
                "recent_emails": EmailRecordSerializer(recent_emails, many=True).data,
                "recent_documents": AnalyzedDocumentSerializer(recent_docs, many=True).data,
            }
        )
