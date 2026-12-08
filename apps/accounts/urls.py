from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import (
    ApiTokenView,
    InvitationAcceptView,
    InvitationInspectView,
    InvitationListCreateView,
    InvitationResendView,
    InvitationRevokeView,
    MeView,
)

urlpatterns = [
    path("auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("auth/me/", MeView.as_view(), name="auth_me"),
    path("auth/api-token/", ApiTokenView.as_view(), name="auth_api_token"),
    path("invitations/", InvitationListCreateView.as_view(), name="invitations_list"),
    path("invitations/<int:pk>/revoke/", InvitationRevokeView.as_view(), name="invitations_revoke"),
    path("invitations/<int:pk>/resend/", InvitationResendView.as_view(), name="invitations_resend"),
    path("invitations/inspect/", InvitationInspectView.as_view(), name="invitations_inspect"),
    path("invitations/accept/", InvitationAcceptView.as_view(), name="invitations_accept"),
]
