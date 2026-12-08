from django.http import FileResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.common.crypto import decrypt_secret
from apps.common.mixins import TenantViewSetMixin
from apps.mail.models import MailboxConnection
from .analyzer import analyze_pdf_document
from .models import AnalyzedDocument, BiomarkerReading
from .serializers import AnalyzedDocumentSerializer, BiomarkerReadingSerializer


class AnalyzedDocumentViewSet(TenantViewSetMixin, viewsets.ModelViewSet):
    queryset = AnalyzedDocument.objects.prefetch_related("biomarkers")
    serializer_class = AnalyzedDocumentSerializer
    filterset_fields = ["doc_kind", "verified"]
    search_fields = ["title", "source_label", "summary", "file_name"]

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def upload(self, request):
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"file": ["Sube un archivo PDF."]}, status=status.HTTP_400_BAD_REQUEST)

        passwords: list[str] = []
        manual_pw = (request.data.get("password") or "").strip()
        if manual_pw:
            passwords.append(manual_pw)

        # Also try user's own encrypted national ID + saved mailbox PDF passwords
        if request.user.national_id_encrypted:
            nid = decrypt_secret(request.user.national_id_encrypted)
            if nid:
                passwords.append(nid)
        for mb in MailboxConnection.objects.filter(user=request.user):
            saved = decrypt_secret(mb.pdf_passwords_encrypted)
            for p in saved.split(","):
                if p.strip():
                    passwords.append(p.strip())

        doc, meta = analyze_pdf_document(
            request.user,
            file_obj.read(),
            file_obj.name,
            source_label=(request.data.get("source_label") or "").strip(),
            passwords=passwords,
        )
        if doc is None:
            return Response(
                {"detail": "El PDF está protegido con contraseña. Indícala para analizarlo."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return Response(
            {"document": AnalyzedDocumentSerializer(doc).data, "meta": meta},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        doc = self.get_object()
        if not doc.file:
            return Response({"detail": "Sin archivo adjunto."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(doc.file.open("rb"), as_attachment=True, filename=doc.file_name or "document.pdf")


class BiomarkerReadingViewSet(TenantViewSetMixin, viewsets.ReadOnlyModelViewSet):
    queryset = BiomarkerReading.objects.select_related("document")
    serializer_class = BiomarkerReadingSerializer
    filterset_fields = ["flag", "document"]
    search_fields = ["name"]
