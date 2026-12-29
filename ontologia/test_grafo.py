"""Behavior tests for the read-only ontology graph explorer."""

from django.contrib.auth import get_user_model
from django.templatetags.static import static
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa

from .models import Concepto, Relacion, VersionOntologia

Usuario = get_user_model()


class GrafoOntologiaTests(TestCase):
    def setUp(self):
        empresa = Empresa.objects.create(nombre="DatosCol")
        self.superuser = Usuario.objects.create_superuser(
            username="revisor-grafo",
            password="secreto-1",
            empresa=empresa,
        )
        self.user = Usuario.objects.create_user(
            username="empresa-grafo",
            password="secreto-1",
            empresa=empresa,
        )
        self.version = VersionOntologia.objects.create(
            numero=1,
            estado=VersionOntologia.Estado.ACTIVA,
            cambios="Versión certificada de prueba",
        )
        self.horneado = Concepto.objects.create(
            nombre="Horneado",
            nombre_canonico_en="Baking",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
        )
        self.quercetina = Concepto.objects.create(
            nombre="Quercetina",
            tipo="compuesto",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
        )
        self.retirado = Concepto.objects.create(
            nombre="Concepto retirado",
            tipo="operacion",
            estado=Concepto.Estado.RETIRADO,
            version=self.version,
        )
        self.candidato = Concepto.objects.create(
            nombre="Concepto candidato",
            tipo="operacion",
            estado=Concepto.Estado.CANDIDATO,
            version=self.version,
        )
        self.relacion = Relacion.objects.create(
            concepto_origen=self.horneado,
            concepto_destino=self.quercetina,
            tipo="transforma",
            version=self.version,
        )
        Relacion.objects.create(
            concepto_origen=self.horneado,
            concepto_destino=self.retirado,
            tipo="sustituye",
            version=self.version,
        )

    def test_graph_view_and_json_endpoint_are_superuser_only(self):
        urls = (reverse("ontologia_grafo"), reverse("ontologia_grafo_datos"))
        self.client.force_login(self.user)
        for url in urls:
            with self.subTest(user="company", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.superuser)
        for url in urls:
            with self.subTest(user="superuser", url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_json_contains_active_nodes_and_edges_between_visible_nodes(self):
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_grafo_datos"))

        self.assertEqual(response["Content-Type"], "application/json")
        payload = response.json()
        self.assertEqual(
            {node["data"]["label"] for node in payload["nodes"]},
            {"Horneado", "Quercetina"},
        )
        self.assertEqual(len(payload["edges"]), 1)
        self.assertEqual(
            payload["edges"][0]["data"],
            {
                "id": str(self.relacion.pk),
                "source": str(self.horneado.pk),
                "target": str(self.quercetina.pk),
                "label": "transforma",
            },
        )
        node = next(
            node
            for node in payload["nodes"]
            if node["data"]["id"] == str(self.horneado.pk)
        )
        self.assertEqual(node["data"]["tipo"], "operacion")
        self.assertEqual(
            node["data"]["url"],
            reverse("ontologia_concepto", args=(self.horneado.pk,)),
        )

    def test_type_and_search_filters_apply_to_view_and_json(self):
        self.client.force_login(self.superuser)

        by_type = self.client.get(reverse("ontologia_grafo"), {"tipo": "compuesto"})
        self.assertContains(by_type, "Quercetina")
        self.assertNotContains(by_type, "Concepto retirado")
        self.assertNotContains(by_type, "Horneado →")

        by_search = self.client.get(reverse("ontologia_grafo_datos"), {"q": "Baking"})
        payload = by_search.json()
        self.assertEqual(
            [node["data"]["label"] for node in payload["nodes"]], ["Horneado"]
        )
        self.assertEqual(payload["edges"], [])

    def test_json_includes_directed_hierarchy_and_relation_edges(self):
        padre = Concepto.objects.create(
            nombre="Operación de transformación",
            tipo="operacion",
            estado=Concepto.Estado.ACTIVO,
            version=self.version,
        )
        self.horneado.padre = padre
        self.horneado.save(update_fields=["padre"])
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_grafo_datos"))

        payload = response.json()
        edges = [edge["data"] for edge in payload["edges"]]
        hierarchy = [
            edge
            for edge in edges
            if edge["source"] == str(padre.pk)
            and edge["target"] == str(self.horneado.pk)
        ]
        self.assertEqual(len(hierarchy), 1)
        self.assertEqual(hierarchy[0]["label"], "jerarquía")
        relation = [
            edge
            for edge in edges
            if edge["source"] == str(self.horneado.pk)
            and edge["target"] == str(self.quercetina.pk)
        ]
        self.assertEqual(len(relation), 1)
        self.assertEqual(relation[0]["label"], "transforma")

        filtered = self.client.get(
            reverse("ontologia_grafo_datos"), {"q": "Baking"}
        ).json()
        self.assertEqual(filtered["edges"], [])

        graph_page = self.client.get(reverse("ontologia_grafo"))
        self.assertContains(
            graph_page,
            'Operación de transformación → <a href="{}">Horneado</a>'.format(
                reverse("ontologia_concepto", args=(self.horneado.pk,))
            ),
        )
        self.assertContains(graph_page, "(jerarquía)")
        self.assertIn(
            '"target-arrow-shape": "triangle"', graph_page.content.decode()
        )

    def test_accessible_adjacency_fallback_is_server_rendered(self):
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_grafo"))

        self.assertContains(response, 'id="grafo-fallback"')
        self.assertContains(response, "Lista accesible de conceptos y relaciones")
        self.assertContains(
            response,
            reverse("ontologia_concepto", args=(self.horneado.pk,)),
        )
        self.assertContains(
            response,
            'Horneado → <a href="{}">Quercetina</a>'.format(
                reverse("ontologia_concepto", args=(self.quercetina.pk,))
            ),
        )
        self.assertContains(response, "transforma")
        self.assertNotContains(response, "Concepto retirado")

    def test_view_loads_only_vendored_cytoscape_and_accessible_controls(self):
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_grafo"))
        content = response.content.decode()

        self.assertContains(response, f'src="{static("vendor/cytoscape.min.js")}"')
        self.assertNotContains(response, "cdn.jsdelivr.net")
        self.assertNotContains(response, "unpkg.com")
        self.assertNotContains(response, "cdnjs.cloudflare.com")
        self.assertIn("prefers-reduced-motion: reduce", content)
        self.assertIn("autoungrabify: true", content)
        self.assertContains(response, 'type="search"')
        self.assertContains(response, 'name="tipo"')

    def test_graph_is_directed_hierarchical_and_styles_nodes_by_type(self):
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_grafo"))
        content = response.content.decode()

        self.assertIn('name: "breadthfirst"', content)
        self.assertIn("directed: true", content)
        self.assertIn('"target-arrow-shape": "triangle"', content)
        self.assertIn('"label": "data(label)"', content)
        self.assertIn('"background-color": "data(color)"', content)
        self.assertIn("typeColors", content)
        self.assertIn("prefers-reduced-motion: reduce", content)
        self.assertContains(response, 'id="grafo-fallback"')

    def test_taller_navigation_links_to_graph(self):
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("ontologia_taller"))

        self.assertContains(response, reverse("ontologia_grafo"))
        self.assertContains(response, ">Grafo</a>")
