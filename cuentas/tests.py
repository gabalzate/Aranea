"""Tests for the home page, login/logout and tenant isolation.

Isolation rules under test (spec S5): with companies A and B and one user
each, user B can never read, list or alter a record of company A, and a
logged-in user never sees another company's name in a view response.

Also covered: the custom createsuperuser command, the admin restriction to
superusers, and the secure configuration rules in aranea/settings.py.
"""

import importlib
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Permission
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa

Usuario = get_user_model()


class HomeViewTests(TestCase):
    def test_home_answers_200_for_anonymous_visitors(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)

    def test_home_shows_no_company_name_to_anonymous_visitors(self):
        Empresa.objects.create(nombre="Empresa Alfa", categoria="cosmetica")
        Empresa.objects.create(nombre="Empresa Beta", categoria="alimentaria")
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Empresa Alfa")
        self.assertNotContains(response, "Empresa Beta")

    def test_home_shows_own_company_name_when_logged_in(self):
        empresa = Empresa.objects.create(nombre="Empresa Alfa", categoria="cosmetica")
        user = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=empresa
        )
        self.client.force_login(user)
        response = self.client.get("/", follow=True)
        self.assertContains(response, "Empresa Alfa")

    def test_home_never_shows_another_company_name(self):
        empresa_a = Empresa.objects.create(nombre="Empresa Alfa", categoria="cosmetica")
        Empresa.objects.create(nombre="Empresa Beta", categoria="alimentaria")
        user = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=empresa_a
        )
        self.client.force_login(user)
        response = self.client.get("/", follow=True)
        self.assertContains(response, "Empresa Alfa")
        self.assertNotContains(response, "Empresa Beta")


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Empresa Alfa", categoria="cosmetica")
        Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa
        )

    def test_login_page_answers_200(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_login_with_valid_credentials_redirects_to_home(self):
        response = self.client.post(
            reverse("login"), {"username": "alfa", "password": "secreto-1"}, follow=True
        )
        self.assertEqual(
            response.redirect_chain,
            [(reverse("home"), 302), (reverse("producto_list"), 302)],
        )
        self.assertContains(response, "Nuevo producto")

    def test_login_with_invalid_credentials_shows_error(self):
        response = self.client.post(
            reverse("login"), {"username": "alfa", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, "Por favor, introduzca un nombre de usuario y clave correctos."
        )

    def test_logout_ends_the_session(self):
        self.client.force_login(Usuario.objects.get(username="alfa"))
        self.client.post(reverse("logout"))
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "Empresa Alfa")


class AccessControlTests(TestCase):
    def test_admin_redirects_anonymous_requests_to_login(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/admin/login/"))

    def test_admin_rejects_non_staff_company_users(self):
        empresa = Empresa.objects.create(nombre="Empresa Alfa", categoria="cosmetica")
        user = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=empresa
        )
        self.client.force_login(user)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/admin/login/"))


class TenantIsolationTests(TestCase):
    """Company B can never read, list or alter records of company A."""

    def setUp(self):
        self.empresa_a = Empresa.objects.create(
            nombre="Empresa Alfa", categoria="cosmetica"
        )
        self.empresa_b = Empresa.objects.create(
            nombre="Empresa Beta", categoria="alimentaria"
        )
        self.user_a = Usuario.objects.create_user(
            username="alfa", password="secreto-1", empresa=self.empresa_a
        )
        self.user_b = Usuario.objects.create_user(
            username="beta", password="secreto-2", empresa=self.empresa_b
        )

    def test_user_cannot_list_other_companys_records(self):
        visible = set(Usuario.objects.for_user(self.user_b))
        self.assertEqual(visible, {self.user_b})

    def test_user_cannot_read_other_companys_record(self):
        with self.assertRaises(Usuario.DoesNotExist):
            Usuario.objects.for_user(self.user_b).get(pk=self.user_a.pk)

    def test_user_cannot_alter_other_companys_record(self):
        updated = Usuario.objects.for_user(self.user_b).filter(
            pk=self.user_a.pk
        ).update(first_name="Hacked")
        self.assertEqual(updated, 0)
        self.user_a.refresh_from_db()
        self.assertEqual(self.user_a.first_name, "")

    def test_users_of_the_same_company_share_the_same_scope(self):
        user_a2 = Usuario.objects.create_user(
            username="alfa2", password="secreto-3", empresa=self.empresa_a
        )
        self.assertEqual(set(Usuario.objects.for_user(self.user_a)), {self.user_a, user_a2})
        self.assertEqual(set(Usuario.objects.for_user(user_a2)), {self.user_a, user_a2})

    def test_anonymous_requests_see_no_records(self):
        self.assertEqual(list(Usuario.objects.for_user(AnonymousUser())), [])

    def test_user_cannot_delete_other_companys_record(self):
        deleted, _ = (
            Usuario.objects.for_user(self.user_b).filter(pk=self.user_a.pk).delete()
        )
        self.assertEqual(deleted, 0)
        self.assertTrue(Usuario.objects.filter(pk=self.user_a.pk).exists())

    def test_superuser_created_with_empresa_through_the_manager_works(self):
        su = Usuario.objects.create_superuser(
            username="datoscol", password="secreto-4", empresa=self.empresa_a
        )
        self.assertTrue(su.is_superuser)
        self.assertTrue(su.is_staff)
        self.assertEqual(su.empresa, self.empresa_a)


class AdminAccessTests(TestCase):
    """The cuentas admin is for DatosCol staff (superusers) only."""

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Empresa Alfa", categoria="cosmetica")

    def test_non_superuser_staff_with_view_permissions_gets_403_on_changelists(self):
        # A company user granted staff and view permissions must still see
        # nothing: only DatosCol staff (superusers) use the admin.
        staff = Usuario.objects.create_user(
            username="staffie", password="secreto-1", empresa=self.empresa, is_staff=True
        )
        for perm in ("view_empresa", "view_usuario"):
            staff.user_permissions.add(Permission.objects.get(codename=perm))
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/admin/cuentas/empresa/").status_code, 403)
        self.assertEqual(self.client.get("/admin/cuentas/usuario/").status_code, 403)

    def test_superuser_can_access_changelists(self):
        su = Usuario.objects.create_superuser(
            username="datoscol", password="secreto-1", empresa=self.empresa
        )
        self.client.force_login(su)
        self.assertEqual(self.client.get("/admin/cuentas/empresa/").status_code, 200)
        self.assertEqual(self.client.get("/admin/cuentas/usuario/").status_code, 200)


class CreateSuperuserCommandTests(TestCase):
    """The custom createsuperuser command requires the operator company."""

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="DatosCol", categoria="operador")

    def test_creates_superuser_belonging_to_the_company(self):
        with mock.patch.dict(os.environ, {"DJANGO_SUPERUSER_PASSWORD": "secreto-1"}):
            call_command(
                "createsuperuser",
                username="operador",
                empresa="DatosCol",
                interactive=False,
            )
        user = Usuario.objects.get(username="operador")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertEqual(user.empresa, self.empresa)
        self.assertTrue(user.check_password("secreto-1"))

    def test_interactive_password_prompt_still_creates_a_usable_superuser(self):
        with mock.patch(
            "cuentas.management.commands.createsuperuser.Command._prompt_password",
            return_value="secreto-interactivo",
        ) as prompt:
            call_command(
                "createsuperuser",
                username="operador-interactivo",
                empresa="DatosCol",
                interactive=True,
            )
        prompt.assert_called_once()
        user = Usuario.objects.get(username="operador-interactivo")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password("secreto-interactivo"))

    def test_noinput_without_password_fails_and_creates_nothing(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("DJANGO_SUPERUSER_PASSWORD", None)
            with self.assertRaisesRegex(CommandError, "DJANGO_SUPERUSER_PASSWORD"):
                call_command(
                    "createsuperuser",
                    username="operador-sin-clave",
                    empresa="DatosCol",
                    interactive=False,
                )
        self.assertFalse(
            Usuario.objects.filter(username="operador-sin-clave").exists()
        )

    def test_unknown_company_exits_with_clear_error_and_creates_nothing(self):
        with self.assertRaises(CommandError) as ctx:
            call_command(
                "createsuperuser",
                username="operador",
                empresa="Nueva",
                interactive=False,
            )
        self.assertIn("Nueva", str(ctx.exception))
        self.assertFalse(Usuario.objects.filter(username="operador").exists())

    def test_create_superuser_without_empresa_is_rejected_by_the_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Usuario.objects.create_superuser(username="huerfano", password="secreto-1")
        self.assertFalse(Usuario.objects.filter(username="huerfano").exists())


class SettingsRulesTests(TestCase):
    """Secure configuration rules from aranea.settings.

    The settings helpers are imported inside setUp because their presence is
    exactly what these tests verify; a module-level import would break test
    collection for the whole file before the implementation exists.
    """

    def setUp(self):
        from aranea import settings as settings_module

        self.settings_module = settings_module
        self.env_debug = settings_module.env_debug
        self.resolve_secret_key = settings_module.resolve_secret_key

    def assert_env_file_values(self, content, expected):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            env_path.write_text(content, encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                self.settings_module.load_env_file(env_path)
                for key, value in expected.items():
                    with self.subTest(key=key):
                        self.assertEqual(os.environ[key], value)

    def test_env_file_strips_matched_double_quotes(self):
        self.assert_env_file_values(
            'QUOTED="alpha beta"\n', {"QUOTED": "alpha beta"}
        )

    def test_env_file_strips_matched_single_quotes(self):
        self.assert_env_file_values(
            "QUOTED='alpha \"beta\"'\n", {"QUOTED": 'alpha "beta"'}
        )

    def test_env_file_preserves_stray_quotes_on_unquoted_values(self):
        self.assert_env_file_values(
            (
                'LEADING_DOUBLE="value\n'
                'TRAILING_DOUBLE=value"\n'
                "LEADING_SINGLE='value\n"
                "TRAILING_SINGLE=value'\n"
            ),
            {
                "LEADING_DOUBLE": '"value',
                "TRAILING_DOUBLE": 'value"',
                "LEADING_SINGLE": "'value",
                "TRAILING_SINGLE": "value'",
            },
        )

    def test_env_file_preserves_mixed_quoting(self):
        self.assert_env_file_values(
            'DOUBLE_SINGLE="value\'\nSINGLE_DOUBLE=\'value"\n',
            {"DOUBLE_SINGLE": '"value\'', "SINGLE_DOUBLE": "'value\""},
        )

    def test_existing_environment_wins_over_env_file(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            env_path.write_text("SETTING=from-file\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"SETTING": "from-shell"}):
                self.settings_module.load_env_file(env_path)
                self.assertEqual(os.environ["SETTING"], "from-shell")

    def test_debug_is_false_unless_explicitly_enabled(self):
        for value in ("", "false", "off", "0", "no"):
            with self.subTest(value=value):
                self.assertIs(self.env_debug({"DJANGO_DEBUG": value}), False)
        self.assertIs(self.env_debug({}), False)

    def test_debug_is_true_when_explicitly_enabled(self):
        for value in ("true", "TRUE", "1", "yes"):
            with self.subTest(value=value):
                self.assertIs(self.env_debug({"DJANGO_DEBUG": value}), True)

    def test_real_key_is_used_when_debug_is_disabled(self):
        key = "a-genuinely-random-production-key-0123456789abcdef"
        self.assertEqual(
            self.resolve_secret_key({"DJANGO_SECRET_KEY": key}, debug=False), key
        )

    def test_missing_key_fails_startup_when_debug_is_disabled(self):
        with self.assertRaises(ImproperlyConfigured) as ctx:
            self.resolve_secret_key({}, debug=False)
        self.assertIn("DJANGO_SECRET_KEY", str(ctx.exception))

    def test_placeholder_keys_are_rejected_when_debug_is_disabled(self):
        for placeholder in ("change-me-in-production", "django-insecure-abc", "changeme"):
            with self.subTest(placeholder=placeholder):
                with self.assertRaises(ImproperlyConfigured):
                    self.resolve_secret_key(
                        {"DJANGO_SECRET_KEY": placeholder}, debug=False
                    )

    def test_missing_key_gets_a_development_key_when_debug_is_enabled(self):
        key = self.resolve_secret_key({}, debug=True)
        self.assertTrue(key.startswith("django-insecure-"))

    def test_real_key_wins_over_the_development_fallback(self):
        key = "a-genuinely-random-development-key-0123456789abcdef"
        self.assertEqual(
            self.resolve_secret_key({"DJANGO_SECRET_KEY": key}, debug=True), key
        )

    def test_test_runs_get_the_development_key_without_env(self):
        key = self.resolve_secret_key({}, debug=False, testing=True)
        self.assertTrue(key.startswith("django-insecure-"))

    development_security_settings = {
        "SESSION_COOKIE_SECURE": False,
        "CSRF_COOKIE_SECURE": False,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "CSRF_COOKIE_SAMESITE": "Lax",
        "SECURE_SSL_REDIRECT": False,
        "SECURE_HSTS_SECONDS": 0,
        "SECURE_HSTS_INCLUDE_SUBDOMAINS": False,
        "SECURE_HSTS_PRELOAD": False,
        "SECURE_PROXY_SSL_HEADER": None,
        "USE_X_FORWARDED_HOST": False,
        "SECURE_CONTENT_TYPE_NOSNIFF": True,
        "X_FRAME_OPTIONS": "DENY",
        "SECURE_REFERRER_POLICY": "same-origin",
    }
    production_security_settings = {
        **development_security_settings,
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
        "SECURE_SSL_REDIRECT": True,
        "SECURE_HSTS_SECONDS": 31536000,
        "SECURE_HSTS_INCLUDE_SUBDOMAINS": True,
        "SECURE_HSTS_PRELOAD": True,
        "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https"),
        "USE_X_FORWARDED_HOST": True,
    }

    def assert_settings_after_reload(self, env, argv, expected):
        controlled_env = {"DJANGO_SECRET_KEY": "test-only-random-signing-key", **env}
        try:
            with mock.patch.dict(os.environ, controlled_env, clear=True):
                with mock.patch.object(sys, "argv", argv):
                    importlib.reload(self.settings_module)
                    for name, value in expected.items():
                        with self.subTest(setting=name):
                            self.assertEqual(getattr(self.settings_module, name), value)
        finally:
            importlib.reload(self.settings_module)

    def test_security_settings_are_enabled_when_debug_is_disabled(self):
        self.assert_settings_after_reload(
            {"DJANGO_DEBUG": "false"},
            ["manage.py"],
            self.production_security_settings,
        )

    def test_security_tunables_can_be_overridden(self):
        self.assert_settings_after_reload(
            {
                "DJANGO_DEBUG": "false",
                "DJANGO_SECURE_SSL_REDIRECT": "false",
                "DJANGO_SECURE_HSTS_SECONDS": "0",
                "DJANGO_USE_X_FORWARDED_HOST": "false",
            },
            ["manage.py"],
            {
                "SECURE_SSL_REDIRECT": False,
                "SECURE_HSTS_SECONDS": 0,
                "USE_X_FORWARDED_HOST": False,
            },
        )

    def test_security_settings_are_not_forced_when_debug_is_enabled(self):
        self.assert_settings_after_reload(
            {
                "DJANGO_DEBUG": "true",
                "DJANGO_SECURE_SSL_REDIRECT": "true",
                "DJANGO_SECURE_HSTS_SECONDS": "31536000",
                "DJANGO_USE_X_FORWARDED_HOST": "true",
            },
            ["manage.py"],
            self.development_security_settings,
        )

    def test_security_settings_are_not_forced_during_tests(self):
        self.assert_settings_after_reload(
            {"DJANGO_DEBUG": "false"},
            ["manage.py", "test"],
            self.development_security_settings,
        )

    def test_non_test_command_with_test_argument_enforces_signing_key(self):
        env = {k: v for k, v in os.environ.items() if k != "DJANGO_SECRET_KEY"}
        env["DJANGO_DEBUG"] = "false"
        try:
            with mock.patch.dict(os.environ, env, clear=True):
                with mock.patch.object(sys, "argv", ["manage.py", "shell", "test"]):
                    with self.assertRaises(ImproperlyConfigured) as ctx:
                        importlib.reload(self.settings_module)
                    self.assertIn("DJANGO_SECRET_KEY", str(ctx.exception))
        finally:
            importlib.reload(self.settings_module)

    def test_settings_module_fails_startup_when_misconfigured(self):
        env = {k: v for k, v in os.environ.items() if k != "DJANGO_SECRET_KEY"}
        env["DJANGO_DEBUG"] = "false"
        try:
            with mock.patch.dict(os.environ, env, clear=True):
                with mock.patch.object(sys, "argv", ["manage.py"]):
                    with self.assertRaises(ImproperlyConfigured) as ctx:
                        importlib.reload(self.settings_module)
                    self.assertIn("DJANGO_SECRET_KEY", str(ctx.exception))
        finally:
            importlib.reload(self.settings_module)
