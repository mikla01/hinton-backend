from django.urls import path

from .views import ActionOpView, AppointmentOpView, SummaryView

urlpatterns = [
    path("summary/", SummaryView.as_view(), name="assistant_summary"),
    path("actions/<int:pk>/<str:op>/", ActionOpView.as_view(), name="assistant_action_op"),
    path("appointments/<int:pk>/<str:op>/", AppointmentOpView.as_view(), name="assistant_appt_op"),
]
