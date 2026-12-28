"""Behavior tests for the active ontology OWL/SKOS export."""

from io import StringIO
from pathlib import Path
import tempfile

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from cuentas.models import Empresa

from .export import BASE_URI, build_ontology_export
from .models import Concepto, Relacion, Sinonimo, VersionOntologia

Usuario = get_user_model()


class OntologyExportTests(TestCase):
    def setUp(self):
        self.version = VersionOntologia.objects.create(
            numero=1,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Versión activa de prueba.",
        )
        self.parent = Concepto.objects.create(
            nombre="Polifenol",
            nombre_canonico_en="Polyphenol",
            tipo="compuesto",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
        )
        self.concept = Concepto.objects.create(
            nombre="Quercetina",
            nombre_canonico_en="Quercetin",
            tipo="compuesto",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
            chebi_id="CHEBI:16243",
            foodon_id="FOODON:00001234",
            po2_id="PO2:0000123",
            uniprot_id="P12345",
            pdb_id="1ABC",
            padre=self.parent,
        )
        self.related = Concepto.objects.create(
            nombre="Flavonoide",
            tipo="familia",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
        )
        Sinonimo.objects.create(
            concepto=self.concept,
            termino="Quercetol",
            idioma="es",
        )
        Relacion.objects.create(
            concepto_origen=self.concept,
            concepto_destino=self.related,
            tipo="pertenece_a",
            version=self.version,
        )
        self.retired = Concepto.objects.create(
            nombre="Concepto retirado",
            tipo="general",
            estado=Concepto.Estado.RETIRADO,
            version=self.version,
        )
        candidate_version = VersionOntologia.objects.create(
            numero=2,
            estado=VersionOntologia.Estado.CANDIDATA,
            cambios="Borrador que no debe exportarse.",
        )
        self.candidate = Concepto.objects.create(
            nombre="Concepto candidato",
            tipo="general",
            estado=Concepto.Estado.ACTIVO,
            version=candidate_version,
        )
        self.concept_uri = URIRef(f"{BASE_URI}concepto-{self.concept.pk}")
        self.parent_uri = URIRef(f"{BASE_URI}concepto-{self.parent.pk}")
        self.related_uri = URIRef(f"{BASE_URI}concepto-{self.related.pk}")

    def test_graph_exports_active_skos_concepts_with_labels_and_relations(self):
        result = build_ontology_export()
        graph = result.graph

        self.assertEqual(result.version, self.version)
        self.assertEqual(result.concept_count, 3)
        self.assertIn((self.concept_uri, RDF.type, SKOS.Concept), graph)
        self.assertIn(
            (self.concept_uri, SKOS.prefLabel, Literal("Quercetina", lang="es")),
            graph,
        )
        self.assertIn(
            (self.concept_uri, SKOS.altLabel, Literal("Quercetin", lang="en")),
            graph,
        )
        self.assertIn(
            (self.concept_uri, SKOS.altLabel, Literal("Quercetol", lang="es")),
            graph,
        )
        self.assertIn((self.concept_uri, SKOS.broader, self.parent_uri), graph)
        self.assertIn((self.concept_uri, SKOS.related, self.related_uri), graph)
        self.assertNotIn(
            URIRef(f"{BASE_URI}concepto-{self.retired.pk}"),
            set(graph.subjects()),
        )
        self.assertNotIn(
            URIRef(f"{BASE_URI}concepto-{self.candidate.pk}"),
            set(graph.subjects()),
        )

    def test_graph_exports_owl_classes_version_and_external_identifiers(self):
        result = build_ontology_export()
        graph = result.graph

        self.assertIn((self.concept_uri, RDF.type, OWL.Class), graph)
        self.assertIn((self.concept_uri, RDFS.subClassOf, self.parent_uri), graph)
        self.assertIn(
            (self.concept_uri, RDFS.label, Literal("Quercetina", lang="es")),
            graph,
        )
        self.assertTrue(
            any(
                isinstance(comment, Literal) and comment.language == "es"
                for comment in graph.objects(self.concept_uri, RDFS.comment)
            )
        )
        self.assertIn(
            (
                URIRef("https://datoscol.co/aranea/ontologia"),
                OWL.versionInfo,
                Literal("1"),
            ),
            graph,
        )
        for external_uri in (
            "http://purl.obolibrary.org/obo/CHEBI_16243",
            "http://purl.obolibrary.org/obo/FOODON_00001234",
            "http://purl.obolibrary.org/obo/PO2_0000123",
            "https://purl.uniprot.org/uniprot/P12345",
        ):
            with self.subTest(external_uri=external_uri):
                self.assertIn(
                    (self.concept_uri, SKOS.exactMatch, URIRef(external_uri)),
                    graph,
                )
        self.assertIn(
            (
                self.concept_uri,
                RDFS.seeAlso,
                URIRef("https://www.rcsb.org/structure/1ABC"),
            ),
            graph,
        )

    def test_turtle_and_rdf_xml_serialize_and_parse_back(self):
        graph = build_ontology_export().graph

        for output_format in ("turtle", "xml"):
            with self.subTest(output_format=output_format):
                serialized = graph.serialize(format=output_format)
                parsed = Graph().parse(data=serialized, format=output_format)
                self.assertTrue(parsed.isomorphic(graph))

    def test_command_writes_parseable_files_and_spanish_summary(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_base = Path(temp_dir) / "ontologia-activa"
            stdout = StringIO()
            stderr = StringIO()

            call_command(
                "exportar_ontologia",
                "--format",
                "both",
                "--out",
                str(output_base),
                stdout=stdout,
                stderr=stderr,
            )

            turtle_path = output_base.with_suffix(".ttl")
            xml_path = output_base.with_suffix(".rdf")
            turtle = Graph().parse(turtle_path, format="turtle")
            xml = Graph().parse(xml_path, format="xml")
            self.assertTrue(turtle.isomorphic(xml))
            self.assertEqual(stderr.getvalue(), "")
            self.assertEqual(
                stdout.getvalue().splitlines(),
                [
                    "Versión activa: 1",
                    "Conceptos exportados: 3",
                    f"Tripletas: {len(turtle)}",
                    f"Archivo Turtle: {turtle_path}",
                    f"Archivo RDF/XML: {xml_path}",
                ],
            )

    def test_download_is_superuser_only_and_returns_parseable_rdf(self):
        empresa = Empresa.objects.create(nombre="DatosCol")
        user = Usuario.objects.create_user(
            username="empresa-exportacion",
            password="secreto-1",
            empresa=empresa,
        )
        superuser = Usuario.objects.create_superuser(
            username="revisor-exportacion",
            password="secreto-1",
            empresa=empresa,
        )
        expected = {
            "turtle": ("text/turtle", "turtle", "ttl"),
            "xml": ("application/rdf+xml", "xml", "rdf"),
        }

        for output_format, (content_type, parser, extension) in expected.items():
            url = reverse("ontologia_exportar", args=(output_format,))
            self.client.logout()
            with self.subTest(output_format=output_format, user="anonymous"):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response.url)

            self.client.force_login(user)
            with self.subTest(output_format=output_format, user="company"):
                self.assertEqual(self.client.get(url).status_code, 403)

            self.client.force_login(superuser)
            with self.subTest(output_format=output_format, user="superuser"):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["Content-Type"], content_type)
                self.assertEqual(
                    response.headers["Content-Disposition"],
                    f'attachment; filename="aranea-ontologia-v1.{extension}"',
                )
                parsed = Graph().parse(data=response.content, format=parser)
                self.assertIn(
                    (self.concept_uri, RDF.type, SKOS.Concept),
                    parsed,
                )
