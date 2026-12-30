from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from cuentas.models import Empresa


@override_settings(ARANEA_MOTOR_WEB=True)
class MotorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        empresa = Empresa.objects.create(nombre="Administración")
        usuarios = get_user_model().objects
        cls.admin = usuarios.create_superuser(username="admin", empresa=empresa)
        cls.staff = usuarios.create_user(username="staff", empresa=empresa, is_staff=True)

    def setUp(self):
        self.client.force_login(self.admin)
        self.addCleanup(cache.delete, "motor:arranque")

    def heartbeat(self, age=0):
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO procrastinate_workers (last_heartbeat) VALUES (%s)",
                [timezone.now() - timedelta(seconds=age)],
            )

    @mock.patch("subprocess.Popen")
    def test_admin_can_see_scope_without_starting_anything(self, launch):
        for page in ("home", "review_queue"):
            response = self.client.get(reverse(page))
            self.assertContains(response, "Iniciar motor de investigación", count=1)
            self.assertContains(response, "Detenido")
            self.assertContains(response, "SESIÓN ACTIVA")
            self.assertNotContains(response, "STATUS: ACTIVO")
            self.assertContains(response, "todas las empresas")
            self.assertContains(response, "créditos")
            self.assertContains(response, reverse("motor_iniciar"))
        self.assertContains(self.client.get(reverse("review_queue")), "Solicitudes en espera")
        launch.assert_not_called()

    @mock.patch("subprocess.Popen")
    def test_protected_post_only(self, launch):
        url = reverse("motor_iniciar")
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(url).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(self.client.get(reverse("motor_estado")).status_code, 403)
        self.assertRedirects(self.client.get(reverse("home")), reverse("producto_list"))
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("home")), "Motor de investigación")
        self.assertRedirects(self.client.post(url), f'{reverse("login")}?next={url}')
        launch.assert_not_called()

    @mock.patch("informes.motor.Thread")
    @mock.patch("subprocess.Popen")
    def test_global_start_is_fixed_and_resubmission_is_safe(self, launch, thread):
        self.heartbeat(age=90)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        client.get(reverse("home"))
        url = reverse("motor_iniciar")
        form = {"csrfmiddlewaretoken": client.cookies["csrftoken"].value,
                "args": "--one-shot", "cola": "otra", "next": "https://invalid.example/"}
        for _ in range(2):
            self.assertRedirects(client.post(url, form), reverse("home"))
        launch.assert_called_once()
        args, kwargs = launch.call_args
        self.assertEqual(args[0][1:], [str(settings.BASE_DIR / "manage.py"), "motor_investigacion"])
        self.assertFalse(kwargs.get("shell"))
        self.assertTrue(kwargs["start_new_session"])
        thread.return_value.start.assert_called_once()
        panel = client.get(reverse("motor_estado"))
        self.assertContains(panel, "Iniciando")
        self.assertNotContains(panel, "Iniciar motor de investigación")

    @mock.patch("subprocess.Popen")
    def test_worker_from_unknown_queue_is_not_claimed_or_duplicated(self, launch):
        self.heartbeat()
        self.client.post(reverse("motor_iniciar"))
        panel = self.client.get(reverse("motor_estado"))
        self.assertContains(panel, "Trabajador externo")
        self.assertNotContains(panel, "Iniciar motor de investigación")
        launch.assert_not_called()

    @override_settings(ARANEA_MOTOR_WEB=False)
    @mock.patch("subprocess.Popen")
    def test_external_supervisor(self, launch):
        self.assertEqual(self.client.post(reverse("motor_iniciar")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("home")), "Iniciar motor de investigación")
        launch.assert_not_called()

    @mock.patch("subprocess.Popen", side_effect=OSError("ruta privada"))
    def test_failure_is_safe_and_allows_retry(self, launch):
        response = self.client.post(reverse("motor_iniciar"), {"desde": "revision"}, follow=True)
        self.assertRedirects(response, reverse("review_queue"))
        self.assertContains(response, "No se pudo iniciar el motor")
        self.assertNotContains(response, "ruta privada")
        self.assertContains(response, "Iniciar motor de investigación")
        launch.assert_called_once()

    @mock.patch("informes.motor.Thread")
    @mock.patch("subprocess.Popen")
    def test_early_exit_is_not_reported_as_active(self, launch, thread):
        launch.return_value.wait.return_value = 1
        self.client.post(reverse("motor_iniciar"))
        watcher = thread.call_args.kwargs
        with self.assertLogs("informes.motor", "ERROR"):
            watcher["target"](*watcher["args"])
        panel = self.client.get(reverse("motor_estado"))
        self.assertContains(panel, "El proceso se interrumpió")
        self.assertContains(panel, "Iniciar motor de investigación")

    @mock.patch("procrastinate.cli.execute_command")
    def test_continuous_worker_and_exclusive_lock(self, execute):
        from informes.motor import estado_motor, reserva_motor

        with reserva_motor() as acquired:
            self.assertTrue(acquired)
            self.assertNotEqual(estado_motor(), "activo")
            with reserva_motor() as second:
                self.assertFalse(second)
            call_command("motor_investigacion")
            execute.assert_not_called()
        call_command("motor_investigacion")
        execute.assert_awaited_once()
        options = execute.await_args.args[0]
        self.assertEqual(list(options["queues"]), ["research"])
        self.assertTrue(options["wait"])
        self.assertEqual(options["concurrency"], 1)
        self.heartbeat()
        with reserva_motor():
            self.assertEqual(estado_motor(), "activo")
            panel = self.client.get(reverse("motor_estado"))
            self.assertContains(panel, "Activo")
            self.assertNotContains(panel, "Iniciar motor de investigación")
        call_command("motor_investigacion")
        execute.assert_awaited_once()
