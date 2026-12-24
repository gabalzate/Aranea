"""Tests for the productos models: tenant isolation, parent-empresa
validation, operation renumbering and the non-null empresa constraint.

Isolation rules under test (spec S5): with companies A and B and one user
each, user B can never read, create, update or delete a product, version,
ingredient, operation or parameter of company A through for_user(). Every
child model additionally rejects on save() a parent that belongs to another
empresa, the renumbering helper yields consecutive positions, and the
database rejects a null empresa.
"""

from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.test import TestCase

from cuentas.models import Empresa
from productos import models as productos_models
from productos.models import Ingrediente, Operacion, Parametro, Producto, Version

Usuario = get_user_model()


class ProductosFixtureTestCase(TestCase):
    """Two companies with one user each and a full A-owned record chain."""

    def setUp(self):
        self.empresa_a = Empresa.objects.create(
            nombre="Empresa Alfa", categoria="alimentaria"
        )
        self.empresa_b = Empresa.objects.create(
            nombre="Empresa Beta", categoria="bebidas"
        )
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
        )
        self.producto_a = Producto.objects.create(
            nombre="Chocolate 70%",
            categoria="alimento",
            objetivo="tienda propia",
            empresa=self.empresa_a,
        )
        self.version_a = Version.objects.create(
            numero=1, fecha=date.today(),
            producto=self.producto_a, empresa=self.empresa_a,
        )
        self.ingrediente_a = Ingrediente.objects.create(
            nombre="Cacao", cantidad=70, unidad="g",
            version=self.version_a, empresa=self.empresa_a,
        )
        self.operacion_a = Operacion.objects.create(
            tipo="Tostado", orden=1, version=self.version_a, empresa=self.empresa_a
        )
        self.parametro_a = Parametro.objects.create(
            nombre="Temperatura", unidad="C", valor="150",
            operacion=self.operacion_a, empresa=self.empresa_a,
        )

    def _chain(self):
        """(model, A-owned record, a field safe to update) for each level."""
        return [
            (Producto, self.producto_a, "nombre"),
            (Version, self.version_a, "cambios"),
            (Ingrediente, self.ingrediente_a, "nombre"),
            (Operacion, self.operacion_a, "tipo"),
            (Parametro, self.parametro_a, "nombre"),
        ]


class TenantIsolationTests(ProductosFixtureTestCase):
    """Company B can never reach company A's records through for_user()."""

    def test_user_b_cannot_list_company_a_records(self):
        for model, record, _ in self._chain():
            with self.subTest(model=model.__name__):
                self.assertNotIn(record, model.objects.for_user(self.user_b))
                self.assertIn(record, model.objects.for_user(self.user_a))

    def test_user_b_cannot_read_company_a_records(self):
        for model, record, _ in self._chain():
            with self.subTest(model=model.__name__):
                with self.assertRaises(model.DoesNotExist):
                    model.objects.for_user(self.user_b).get(pk=record.pk)

    def test_user_b_cannot_update_company_a_records(self):
        for model, record, field in self._chain():
            with self.subTest(model=model.__name__):
                updated = model.objects.for_user(self.user_b).filter(
                    pk=record.pk
                ).update(**{field: "Hacked"})
                self.assertEqual(updated, 0)
                record.refresh_from_db()
                self.assertNotEqual(getattr(record, field), "Hacked")

    def test_user_b_cannot_delete_company_a_records(self):
        for model, record, _ in self._chain():
            with self.subTest(model=model.__name__):
                deleted, _ = model.objects.for_user(self.user_b).filter(
                    pk=record.pk
                ).delete()
                self.assertEqual(deleted, 0)
                self.assertTrue(model.objects.filter(pk=record.pk).exists())

    def test_records_created_by_user_b_stay_within_company_b(self):
        producto_b = Producto.objects.for_user(self.user_b).create(
            nombre="Jugo de mora", categoria="bebida", objetivo="supermercado",
            empresa=self.empresa_b,
        )
        version_b = Version.objects.for_user(self.user_b).create(
            numero=1, fecha=date.today(),
            producto=producto_b, empresa=self.empresa_b,
        )
        ingrediente_b = Ingrediente.objects.for_user(self.user_b).create(
            nombre="Mora", version=version_b, empresa=self.empresa_b
        )
        operacion_b = Operacion.objects.for_user(self.user_b).create(
            tipo="Embalaje", orden=1, version=version_b, empresa=self.empresa_b
        )
        parametro_b = Parametro.objects.for_user(self.user_b).create(
            nombre="Velocidad", unidad="botellas/min",
            operacion=operacion_b, empresa=self.empresa_b,
        )
        created = [
            (Producto, producto_b),
            (Version, version_b),
            (Ingrediente, ingrediente_b),
            (Operacion, operacion_b),
            (Parametro, parametro_b),
        ]
        for model, record in created:
            with self.subTest(model=model.__name__):
                self.assertIn(record, model.objects.for_user(self.user_b))
                self.assertNotIn(record, model.objects.for_user(self.user_a))

    def test_scoped_create_rejects_another_companys_empresa(self):
        before = Producto.objects.count()
        with self.assertRaisesRegex(ValueError, "empresa"):
            Producto.objects.for_user(self.user_b).create(
                nombre="Producto indebido",
                categoria="alimento",
                objetivo="supermercado",
                empresa=self.empresa_a,
            )
        self.assertEqual(Producto.objects.count(), before)

    def test_scoped_bulk_create_rejects_another_companys_empresa(self):
        before = Producto.objects.count()
        with self.assertRaisesRegex(ValueError, "empresa"):
            Producto.objects.for_user(self.user_b).bulk_create(
                [
                    Producto(
                        nombre="Producto indebido",
                        categoria="alimento",
                        objetivo="supermercado",
                        empresa=self.empresa_a,
                    )
                ]
            )
        self.assertEqual(Producto.objects.count(), before)

    def test_anonymous_users_see_no_records(self):
        for model, _, _ in self._chain():
            with self.subTest(model=model.__name__):
                self.assertEqual(list(model.objects.for_user(AnonymousUser())), [])


class EmpresaMismatchTests(ProductosFixtureTestCase):
    """A child record whose empresa differs from its parent's is rejected."""

    def test_parent_guard_documentation_limits_the_guarantee_to_save(self):
        documentation = productos_models.__doc__
        self.assertIn("save()", documentation)
        self.assertIn("QuerySet.update()", documentation)
        self.assertIn("bulk_create()", documentation)
        self.assertIn("raw SQL", documentation)
        self.assertNotIn("never", documentation)

    def _producto_b(self):
        return Producto.objects.create(
            nombre="Jugo de mora", categoria="bebida", objetivo="supermercado",
            empresa=self.empresa_b,
        )

    def _version_b(self):
        return Version.objects.create(
            numero=1, fecha=date.today(),
            producto=self._producto_b(), empresa=self.empresa_b,
        )

    def test_version_rejected_when_producto_belongs_to_other_empresa(self):
        version = Version(
            numero=2, fecha=date.today(),
            producto=self._producto_b(), empresa=self.empresa_a,
        )
        with self.assertRaises(ValueError) as ctx:
            version.save()
        self.assertIn("producto", str(ctx.exception))
        self.assertIn("empresa", str(ctx.exception))
        self.assertIsNone(version.pk)

    def test_version_rejected_when_version_origen_belongs_to_other_empresa(self):
        version = Version(
            numero=2, fecha=date.today(), producto=self.producto_a,
            version_origen=self._version_b(), empresa=self.empresa_a,
        )
        with self.assertRaises(ValueError) as ctx:
            version.save()
        self.assertIn("version_origen", str(ctx.exception))
        self.assertIsNone(version.pk)

    def test_version_accepts_a_same_empresa_version_origen(self):
        version = Version(
            numero=2, fecha=date.today(), producto=self.producto_a,
            version_origen=self.version_a, empresa=self.empresa_a,
        )
        version.save()
        self.assertIsNotNone(version.pk)

    def test_ingrediente_rejected_when_version_belongs_to_other_empresa(self):
        ingrediente = Ingrediente(
            nombre="Mora", version=self._version_b(), empresa=self.empresa_a
        )
        with self.assertRaises(ValueError) as ctx:
            ingrediente.save()
        self.assertIn("version", str(ctx.exception))
        self.assertIsNone(ingrediente.pk)

    def test_operacion_rejected_when_version_belongs_to_other_empresa(self):
        operacion = Operacion(
            tipo="Embalaje", orden=1, version=self._version_b(), empresa=self.empresa_a
        )
        with self.assertRaises(ValueError) as ctx:
            operacion.save()
        self.assertIn("version", str(ctx.exception))
        self.assertIsNone(operacion.pk)

    def test_parametro_rejected_when_operacion_belongs_to_other_empresa(self):
        operacion_b = Operacion.objects.create(
            tipo="Embalaje", orden=1, version=self._version_b(), empresa=self.empresa_b
        )
        parametro = Parametro(
            nombre="Velocidad", unidad="botellas/min",
            operacion=operacion_b, empresa=self.empresa_a,
        )
        with self.assertRaises(ValueError) as ctx:
            parametro.save()
        self.assertIn("operacion", str(ctx.exception))
        self.assertIsNone(parametro.pk)


class RenumberTests(ProductosFixtureTestCase):
    """The renumbering helper yields consecutive positions starting at 1."""

    def test_renumber_assigns_consecutive_positions(self):
        version = self.version_a
        mezclado = Operacion.objects.create(
            tipo="Mezclado", orden=3, version=version, empresa=self.empresa_a
        )
        embalaje = Operacion.objects.create(
            tipo="Embalaje", orden=1, version=version, empresa=self.empresa_a
        )
        horneado = Operacion.objects.create(
            tipo="Horneado", orden=10, version=version, empresa=self.empresa_a
        )
        version.renumber_operations()
        self.assertEqual(
            {op.pk: op.orden for op in version.operaciones.all()},
            {self.operacion_a.pk: 1, embalaje.pk: 2, mezclado.pk: 3, horneado.pk: 4},
        )

    def test_renumber_rolls_back_every_position_when_a_save_fails(self):
        mezclado = Operacion.objects.create(
            tipo="Mezclado", orden=5, version=self.version_a, empresa=self.empresa_a
        )
        embalaje = Operacion.objects.create(
            tipo="Embalaje", orden=10, version=self.version_a, empresa=self.empresa_a
        )
        original_positions = {
            self.operacion_a.pk: 1,
            mezclado.pk: 5,
            embalaje.pk: 10,
        }
        original_save = Operacion.save

        def fail_on_last_operation(operation, *args, **kwargs):
            if operation.pk == embalaje.pk:
                raise RuntimeError("Forced renumbering failure")
            return original_save(operation, *args, **kwargs)

        with mock.patch.object(Operacion, "save", fail_on_last_operation):
            with self.assertRaisesRegex(RuntimeError, "Forced renumbering failure"):
                self.version_a.renumber_operations()

        self.assertEqual(
            {op.pk: op.orden for op in self.version_a.operaciones.all()},
            original_positions,
        )

    def test_renumber_keeps_already_consecutive_positions(self):
        self.version_a.renumber_operations()
        self.operacion_a.refresh_from_db()
        self.assertEqual(self.operacion_a.orden, 1)


class NullEmpresaTests(ProductosFixtureTestCase):
    """The empresa foreign key is non-null at the database level."""

    def test_database_rejects_null_empresa(self):
        cases = [
            (Producto, dict(nombre="X", categoria="c", objetivo="o")),
            (Version, dict(numero=9, fecha=date.today(), producto=self.producto_a)),
            (Ingrediente, dict(nombre="X", version=self.version_a)),
            (Operacion, dict(tipo="X", orden=1, version=self.version_a)),
            (Parametro, dict(nombre="X", unidad="u", operacion=self.operacion_a)),
        ]
        for model, kwargs in cases:
            with self.subTest(model=model.__name__):
                before = model.objects.count()
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        model.objects.create(empresa=None, **kwargs)
                self.assertEqual(model.objects.count(), before)
