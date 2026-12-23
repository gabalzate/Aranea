"""Custom createsuperuser for the ARANEA platform.

The stock command calls create_superuser() without an `empresa`, but
`Usuario.empresa` is a non-null foreign key: a superuser must belong to an
existing company record (for example "DatosCol" for DatosCol operators).
This command therefore requires the company as an argument.
"""

import getpass
import os

from django.contrib.auth.management.commands.createsuperuser import (
    Command as CreatesuperuserCommand,
)
from django.contrib.auth.password_validation import validate_password
from django.core import exceptions
from django.core.management.base import CommandError
from django.db import DEFAULT_DB_ALIAS, connections

from cuentas.models import Empresa


class Command(CreatesuperuserCommand):
    help = (
        "Create a platform superuser belonging to an existing company "
        "(Empresa). Used by DatosCol staff to bootstrap access; company "
        "users are created in the Django admin instead."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--username",
            required=True,
            help="Login name of the superuser.",
        )
        parser.add_argument(
            "--email",
            default="",
            help="Email address of the superuser (optional).",
        )
        parser.add_argument(
            "--empresa",
            required=True,
            metavar="NOMBRE",
            help=(
                "Name of the existing company (Empresa) the superuser "
                'belongs to, for example "DatosCol" for DatosCol operators.'
            ),
        )
        parser.add_argument(
            "--database",
            default=DEFAULT_DB_ALIAS,
            choices=tuple(connections),
        )
        parser.add_argument(
            "--noinput",
            "--no-input",
            action="store_false",
            dest="interactive",
            help=(
                "Do not prompt for a password; set DJANGO_SUPERUSER_PASSWORD "
                "instead. Without it the superuser cannot log in until a "
                "password is set."
            ),
        )

    def handle(self, *args, **options):
        username = options["username"]
        database = options["database"]

        error_msg = self._validate_username(
            username, self.username_field.verbose_name, database
        )
        if error_msg:
            raise CommandError(error_msg)

        nombre = options["empresa"]
        try:
            empresa = Empresa.objects.using(database).get(nombre=nombre)
        except Empresa.DoesNotExist:
            raise CommandError(
                f'Empresa "{nombre}" does not exist. Create the company '
                "first, for example with: uv run python manage.py shell -c "
                f'"from cuentas.models import Empresa; '
                f"Empresa.objects.get_or_create(nombre='{nombre}', "
                f'defaults={{"categoria": "operador"}})"'
            )

        if options["interactive"]:
            password = self._prompt_password(
                self.UserModel(username=username, empresa=empresa)
            )
        else:
            password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
            if not password:
                self.stdout.write(
                    "No password provided (set DJANGO_SUPERUSER_PASSWORD or "
                    "run interactively); the superuser will not be able to "
                    "log in until a password is set."
                )

        self.UserModel._default_manager.db_manager(database).create_superuser(
            username=username,
            email=options["email"],
            password=password,
            empresa=empresa,
        )
        if options["verbosity"] >= 1:
            self.stdout.write("Superuser created successfully.")

    def _prompt_password(self, fake_user):
        while True:
            password = getpass.getpass()
            password2 = getpass.getpass("Password (again): ")
            if password != password2:
                self.stderr.write("Error: Your passwords didn't match.")
                continue
            if not password.strip():
                self.stderr.write("Error: Blank passwords aren't allowed.")
                continue
            try:
                validate_password(password2, fake_user)
            except exceptions.ValidationError as err:
                self.stderr.write("\n".join(err.messages))
                response = input(
                    "Bypass password validation and create user anyway? [y/N]: "
                )
                if response.lower() != "y":
                    continue
            return password
