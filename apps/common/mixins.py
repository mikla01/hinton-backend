"""Multi-tenant queryset mixin: guarantees strict per-user data isolation."""


class TenantViewSetMixin:
    """Every ViewSet inheriting this only reads and mutates rows owned by request.user."""

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
