"""Regression tests from independent verification of the screens (spec S3)."""

from django.urls import reverse

from productos.test_views import ScreensTestCase


class MoveStepPostOnlyTests(ScreensTestCase):
    """Moving a step is a mutation: it must not happen on a GET request."""

    def test_get_on_move_url_does_not_move_the_step(self):
        self.client.post(
            reverse("operacion_create", args=[self.producto_a.pk]),
            {"tipo": "Mezclado"},
        )
        paso = self.version_a.operaciones.get(tipo="Mezclado")

        response = self.client.get(
            reverse("operacion_move", args=[paso.pk, "up"])
        )

        self.assertEqual(response.status_code, 405)
        paso.refresh_from_db()
        self.assertEqual(paso.orden, 2)
