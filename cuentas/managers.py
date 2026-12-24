"""Tenant-scoped querysets and managers.

Every model that belongs to a company (carries a non-null `empresa` foreign
key) uses `TenantManager` as its default manager. All reads and writes for
company users go through `objects.for_user(user)`, which only ever returns
rows whose `empresa` is the user's own company and rejects create() and
bulk_create() calls for any other company. The next app (`productos`) reuses
this by declaring `objects = TenantManager()` on each model with a non-null
`empresa` FK and routing every query through `for_user()`.
"""

from django.contrib.auth.models import UserManager
from django.db import models


class TenantQuerySet(models.QuerySet):
    """QuerySet for models that carry a non-null `empresa` foreign key."""

    def for_user(self, user):
        """Scope reads and creation to the user's own company."""
        if not getattr(user, "is_authenticated", False) or user.empresa_id is None:
            return self.none()
        queryset = self.filter(empresa_id=user.empresa_id)
        queryset._tenant_empresa_id = user.empresa_id
        return queryset

    def _check_tenant_empresa(self, empresa_id):
        scoped_empresa_id = getattr(self, "_tenant_empresa_id", None)
        if scoped_empresa_id is not None and empresa_id != scoped_empresa_id:
            raise ValueError(
                f"Cannot create a {self.model.__name__} with an empresa "
                "different from the scoped user's empresa."
            )

    def create(self, **kwargs):
        empresa = kwargs.get("empresa")
        empresa_id = kwargs.get("empresa_id", getattr(empresa, "pk", None))
        self._check_tenant_empresa(empresa_id)
        return super().create(**kwargs)

    def bulk_create(self, objs, *args, **kwargs):
        if getattr(self, "_tenant_empresa_id", None) is not None:
            objs = list(objs)
            for obj in objs:
                self._check_tenant_empresa(obj.empresa_id)
        return super().bulk_create(objs, *args, **kwargs)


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
