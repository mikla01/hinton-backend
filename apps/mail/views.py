from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.mixins import TenantViewSetMixin
from .models import EmailRecord, MailboxConnection, TrustedSource
from .scanner import test_mailbox_connection
from .serializers import EmailRecordSerializer, MailboxConnectionSerializer, TrustedSourceSerializer
from .tasks import scan_mailbox_task


class MailboxConnectionViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    queryset = MailboxConnection.objects.all()
    serializer_class = MailboxConnectionSerializer

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        mb = self.get_object()
        try:
            res = test_mailbox_connection(mb)
            return Response(res, status=status.HTTP_200_OK if res.get("ok") else status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response({"ok": False, "error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"])
    def scan(self, request, pk=None):
        mb = self.get_object()
        scan_mailbox_task.delay(mb.id)
        return Response({"queued": True}, status=status.HTTP_202_ACCEPTED)


class TrustedSourceViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    queryset = TrustedSource.objects.all()
    serializer_class = TrustedSourceSerializer
    filterset_fields = ["kind", "active"]
    search_fields = ["name", "email_or_domain"]


class EmailRecordViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    queryset = EmailRecord.objects.select_related("trusted_source")
    serializer_class = EmailRecordSerializer
    filterset_fields = ["classification", "status", "needs_reply", "has_pdf"]
    search_fields = ["sender", "subject", "ai_summary", "waiting_on"]
