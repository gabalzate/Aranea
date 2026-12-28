"""Write the active ontology OWL/SKOS export to local files."""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ...export import build_ontology_export
from ...models import VersionOntologia


class Command(BaseCommand):
    help = "Exporta la versión activa de la ontología en OWL/SKOS."

    def add_arguments(self, parser):
        parser.add_argument(
            "--format",
            dest="output_format",
            choices=("turtle", "xml", "both"),
            default="turtle",
            help="Formato de salida: turtle, xml o both (por defecto: turtle).",
        )
        parser.add_argument(
            "--out",
            required=True,
            help=(
                "Ruta del archivo. Con --format both, ruta base para las "
                "extensiones .ttl y .rdf."
            ),
        )

    def handle(self, *args, **options):
        try:
            result = build_ontology_export()
        except VersionOntologia.DoesNotExist as error:
            raise CommandError("No hay una versión activa de la ontología.") from error

        output = Path(options["out"])
        if options["output_format"] == "both":
            targets = (
                ("turtle", output.with_suffix(".ttl"), "Turtle"),
                ("xml", output.with_suffix(".rdf"), "RDF/XML"),
            )
        else:
            targets = (
                (
                    options["output_format"],
                    output,
                    "Turtle" if options["output_format"] == "turtle" else "RDF/XML",
                ),
            )

        written = []
        for output_format, path, label in targets:
            path.write_text(
                result.graph.serialize(format=output_format),
                encoding="utf-8",
            )
            written.append((label, path))

        self.stdout.write(f"Versión activa: {result.version.numero}")
        self.stdout.write(f"Conceptos exportados: {result.concept_count}")
        self.stdout.write(f"Tripletas: {len(result.graph)}")
        for label, path in written:
            self.stdout.write(f"Archivo {label}: {path}")
