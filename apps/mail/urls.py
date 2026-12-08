from rest_framework.routers import DefaultRouter

from .views import EmailRecordViewSet, MailboxConnectionViewSet, TrustedSourceViewSet

router = DefaultRouter()
router.register("mailboxes", MailboxConnectionViewSet, basename="mailboxes")
router.register("trusted-sources", TrustedSourceViewSet, basename="trusted-sources")
router.register("emails", EmailRecordViewSet, basename="emails")

urlpatterns = router.urls
