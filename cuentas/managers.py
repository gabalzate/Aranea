"""Tenant-scoped querysets and managers.

Every model that belongs to a company (carries a non-null `empresa` foreign
key) uses `TenantManager` as its default manager. All reads and writes for
company users go through `objects.for_user(user)`, which only ever returns
rows whose `empresa` is the user's own company. The next app (`productos`)
reuses this by declaring `objects = TenantManager()` on each model with a
non-null `empresa` FK and routing every query through `for_user()`.
"""

from django.contrib.auth.models import UserManager
from django.db import models


class TenantQuerySet(models.QuerySet):
    """QuerySet for models that carry a non-null `empresa` foreign key."""

    def for_user(self, user):
        """Rows of the user's own company only; nothing for anonymous users."""
        if not getattr(user, "is_authenticated", False) or user.empresa_id is None:
            return self.none()
        return self.filter(empresa_id=user.empresa_id)


class TenantManager(models.Manager):
    """Default manager for tenant-scoped models; see TenantQuerySet."""

    def get_queryset(self):
        return TenantQuerySet(self.model, using=self._db)

    def for_user(self, user):
        return self.get_queryset().for_user(user)


class TenantUserManager(TenantManager, UserManager):
    """TenantManager combined with UserManager.

    Adds the tenant-scoped for_user() to the standard user manager so
    create_user()/createsuperuser keep working unchanged.
    """
