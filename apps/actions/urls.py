from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import ActionItemViewSet, AppointmentViewSet, DashboardSummaryView

router = DefaultRouter()
router.register("actions", ActionItemViewSet, basename="actions")
router.register("appointments", AppointmentViewSet, basename="appointments")

urlpatterns = [
    path("dashboard/", DashboardSummaryView.as_view(), name="dashboard_summary"),
    *router.urls,
]
