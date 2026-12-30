from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Empresa
from productos.models import Producto, Version


class ProcesoGuiadoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        empresa = Empresa.objects.create(nombre="Taller")
        cls.user = get_user_model().objects.create_user(username="autor", empresa=empresa)
        producto = Producto.objects.create(
            empresa=empresa, nombre="Bebida", categoria="bebidas", objetivo="Venta"
        )
        cls.version = Version.objects.create(
            empresa=empresa, producto=producto, numero=1, fecha=date.today()
        )
        cls.hub = reverse("producto_expediente", args=[producto.pk])
        cls.editor = reverse("version_detail", args=[producto.pk])
        cls.add = reverse("operacion_create", args=[producto.pk])
        cls.ingredient = reverse("ingrediente_create", args=[producto.pk])

    def setUp(self):
        self.client.force_login(self.user)

    def test_empty_workspace_and_first_prompt(self):
        hub = self.client.get(self.hub)
        self.assertContains(hub, "Empezar a escribir")
        self.assertContains(hub, f'href="{self.editor}"')
        page = self.client.get(self.editor)
        self.assertContains(page, "¿Qué haces primero?")
        html = page.content.decode()
        self.assertLess(html.index('</textarea>'), html.index('+ Añadir paso'))
        self.assertLess(html.index('+ Añadir paso'), html.index('id="diagnostico"'))

    def test_add_continue_and_revise(self):
        self.client.post(self.ingredient, {"nombre": "Cacao"})
        response = self.client.post(
            self.add, {"descripcion": "Mezclo el cacao"}, HTTP_HX_REQUEST="true", follow=True
        )
        self.assertContains(response, 'id="draft"')
        self.assertNotContains(response, "<!DOCTYPE")
        self.assertContains(response, "¿Qué haces después?")
        self.assertContains(response, "Idea local no validada", count=1)
        self.assertContains(response, "textura")
        self.assertRedirects(self.client.post(self.add, {"tipo": "Envasado"}), self.editor)
        hub = self.client.get(self.hub)
        self.assertContains(hub, "Continuar editando")
        self.assertContains(hub, "Cacao")
        html = hub.content.decode()
        self.assertLess(html.index("Mezclo el cacao"), html.index("Envasado"))
        self.assertLess(html.index("Envasado"), html.index("data-seccion="))
        paso = self.version.operaciones.get(orden=1)
        edited = self.client.post(
            reverse("operacion_edit", args=[paso.pk]), {"descripcion": "Preparo"}, follow=True
        )
        self.assertContains(edited, "Idea local no validada", count=2)
        self.assertNotContains(edited, "textura")
        self.assertContains(edited, "cambio observable")
        self.assertContains(edited, "cierre del envase")
        error = self.client.post(reverse("parametro_create", args=[paso.pk]), {})
        self.assertContains(error, "<details open>")
        self.assertContains(error, "Este campo es obligatorio")

    def test_first_action_precedes_later_nouns(self):
        response = self.client.post(
            self.add, {"descripcion": "Envaso la mezcla en botellas"}, follow=True
        )
        self.assertContains(response, "Idea local no validada", count=1)
        self.assertContains(response, "cierre del envase")
        self.assertNotContains(response, "textura")

    def test_recognized_type_precedes_description(self):
        response = self.client.post(
            self.add, {"tipo": "Envasado", "descripcion": "Mezcla en botellas"}, follow=True
        )
        self.assertContains(response, "cierre del envase")
        self.assertNotContains(response, "textura")

    def test_blank_step_can_be_identified_later(self):
        self.assertRedirects(self.client.post(self.add, {}), self.editor)
        page = self.client.get(self.editor)
        question = "¿Qué cambia entre el inicio y el final de este paso?"
        self.assertContains(page, "Paso 1:", count=1)
        self.assertContains(page, question, count=1)
        self.assertContains(page, "Idea local no validada", count=1)
        edit = reverse("operacion_edit", args=[self.version.operaciones.get().pk])
        self.assertContains(page, f'href="{edit}"')
        updated = self.client.post(edit, {"descripcion": "Mezclo el cacao"}, follow=True)
        self.assertContains(updated, "Paso 1:", count=1)
        self.assertContains(updated, "Mezclo el cacao")
        self.assertContains(updated, "textura")
        self.assertNotContains(updated, question)

    def test_agito_selects_mixing(self):
        page = self.client.post(self.add, {"descripcion": "Agito el frasco"}, follow=True)
        self.assertContains(page, "textura", count=1)
        self.assertNotContains(page, "cambio observable")

    def test_sello_selects_packaging(self):
        page = self.client.post(self.add, {"descripcion": "Sello la botella"}, follow=True)
        self.assertContains(page, "cierre del envase", count=1)
        self.assertNotContains(page, "cambio observable")

    def test_frozen_preview_and_read_only_fragment(self):
        self.client.post(self.add, {"tipo": "Envasado"})
        self.version.estado = Version.Estado.CONGELADA
        self.version.save()
        # The only permitted action creates a successor, never edits this version.
        url = reverse("version_modificar", args=[self.version.producto_id, self.version.pk])
        hub = self.client.get(self.hub)
        self.assertContains(hub, "Ver en solo lectura")
        self.assertContains(hub, "Modificar fórmula y proceso")
        self.assertContains(hub, f'<form method="post" action="{url}">')
        page = self.client.get(self.editor, HTTP_HX_REQUEST="true")
        self.assertContains(page, "cierre del envase")
        self.assertContains(page, "<form", count=1)
        self.assertContains(page, f'<form method="post" action="{url}">')
        self.assertNotContains(page, "Editar paso")
        self.assertNotContains(page, 'id="nuevo-paso"')
