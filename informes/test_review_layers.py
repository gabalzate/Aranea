"""Behavior tests for batched, in-place review-layer updates."""

from django.contrib.auth import get_user_model
from django.urls import reverse

from informes.models import Aseveracion, EjecucionAnalisis, RevisionInforme
from informes.tests import InformesFixtureTestCase

Usuario = get_user_model()


class ReviewLayerBatchTests(InformesFixtureTestCase):
    def setUp(self):
        super().setUp()
        self.superuser = Usuario.objects.create_superuser(
            username="datoscol-layers",
            password="secreto-4",
            empresa=self.empresa_a,
        )
        self.ejecucion = self.create_execution(
            estado=EjecucionAnalisis.Estado.COMPLETADA
        )
        self.revision = RevisionInforme.objects.create(
            **self.revision_kwargs(
                self.ejecucion, estado=RevisionInforme.Estado.EN_REVISION
            )
        )
        self.aseveracion = self.create_assertion(self.ejecucion)

    def batch_url(self):
        return reverse(
            "review_layers", args=[self.revision.pk, self.aseveracion.pk]
        )

    def valid_payload(self):
        return {
            "revision_bibliografica": Aseveracion.Revision.VERIFICADA,
            "revision_estructural": Aseveracion.Revision.OBSERVADA,
            "revision_mecanistica": Aseveracion.Revision.VERIFICADA,
        }

    def test_batch_endpoint_saves_all_three_layers_and_returns_fragment(self):
        self.client.force_login(self.superuser)

        response = self.client.post(self.batch_url(), self.valid_payload())

        self.assertEqual(response.status_code, 200)
        self.aseveracion.refresh_from_db()
        self.assertEqual(
            self.aseveracion.revision_bibliografica,
            Aseveracion.Revision.VERIFICADA,
        )
        self.assertEqual(
            self.aseveracion.revision_estructural,
            Aseveracion.Revision.OBSERVADA,
        )
        self.assertEqual(
            self.aseveracion.revision_mecanistica,
            Aseveracion.Revision.VERIFICADA,
        )
        content = response.content.decode()
        self.assertNotIn("<html", content)
        self.assertNotIn("Revisión #", content)
        self.assertIn(f'id="review-layers-{self.aseveracion.pk}"', content)
        self.assertIn("Capas de revisión actualizadas.", content)
        self.assertEqual(content.count("<select"), 3)
        self.assertEqual(content.count(">Guardar</button>"), 1)

    def test_batch_endpoint_rejects_non_superusers_without_saving(self):
        original = (
            self.aseveracion.revision_bibliografica,
            self.aseveracion.revision_estructural,
            self.aseveracion.revision_mecanistica,
        )
        self.client.force_login(self.user_a)

        response = self.client.post(self.batch_url(), self.valid_payload())

        self.assertEqual(response.status_code, 403)
        self.aseveracion.refresh_from_db()
        self.assertEqual(
            (
                self.aseveracion.revision_bibliografica,
                self.aseveracion.revision_estructural,
                self.aseveracion.revision_mecanistica,
            ),
            original,
        )

    def test_invalid_choice_rerenders_errors_and_saves_nothing(self):
        original = (
            self.aseveracion.revision_bibliografica,
            self.aseveracion.revision_estructural,
            self.aseveracion.revision_mecanistica,
        )
        payload = self.valid_payload()
        payload["revision_estructural"] = "invalida"
        self.client.force_login(self.superuser)

        response = self.client.post(self.batch_url(), payload)

        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertNotIn("<html", content)
        self.assertIn("Selecciona un estado de revisión válido.", content)
        self.assertIn(f'id="review-layers-{self.aseveracion.pk}"', content)
        self.aseveracion.refresh_from_db()
        self.assertEqual(
            (
                self.aseveracion.revision_bibliografica,
                self.aseveracion.revision_estructural,
                self.aseveracion.revision_mecanistica,
            ),
            original,
        )

    def test_detail_renders_one_responsive_group_with_one_save_button(self):
        self.client.force_login(self.superuser)

        response = self.client.get(
            reverse("review_detail", args=[self.revision.pk])
        )

        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertEqual(content.count('class="review-layer__batch"'), 1)
        self.assertEqual(content.count("<select"), 3)
        self.assertEqual(content.count(">Guardar estado</button>"), 0)
        self.assertEqual(content.count(">Guardar</button>"), 1)
        for field_name in (
            "revision_bibliografica",
            "revision_estructural",
            "revision_mecanistica",
        ):
            with self.subTest(field_name=field_name):
                self.assertIn(f'name="{field_name}"', content)
        self.assertIn(f'hx-target="#review-layers-{self.aseveracion.pk}"', content)
        self.assertIn('hx-swap="outerHTML"', content)
        self.assertIn("review-layer__fields", content)
