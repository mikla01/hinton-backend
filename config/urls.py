from django.urls import include, path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health(_request):
    return Response({"status": "ok", "service": "hinton-backend"})


urlpatterns = [
    path("api/health/", health),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.mail.urls")),
    path("api/", include("apps.documents.urls")),
    path("api/", include("apps.actions.urls")),
    path("api/assistant/", include("apps.assistant.urls")),
]
