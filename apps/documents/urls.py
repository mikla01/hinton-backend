from rest_framework.routers import DefaultRouter

from .views import AnalyzedDocumentViewSet, BiomarkerReadingViewSet

router = DefaultRouter()
router.register("documents", AnalyzedDocumentViewSet, basename="documents")
router.register("biomarkers", BiomarkerReadingViewSet, basename="biomarkers")

urlpatterns = router.urls
