"""Forms for the product, formula and process screens (spec S3, S4)."""

from django import forms

from productos.models import Ingrediente, Operacion, Parametro, Producto


class ProductoForm(forms.ModelForm):
    """Nombre and category at creation; optional commercial goal on edit."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance._state.adding:
            del self.fields["objetivo"]
            return

        objetivo = self.fields["objetivo"]
        objetivo.required = False
        objetivo.label = "Objetivo comercial (opcional)"
        objetivo.help_text = "Ejemplo: vender en supermercados locales."
        key = self.add_prefix("objetivo")
        if self.is_bound and key not in self.data:
            self.data = self.data.copy()
            self.data[key] = self.instance.objetivo

    class Meta:
        model = Producto
        fields = ["nombre", "categoria", "objetivo"]
        labels = {"categoria": "Categoría"}


class IngredienteForm(forms.ModelForm):
    """Nombre required; cantidad, unidad and proveedor optional."""

    class Meta:
        model = Ingrediente
        fields = ["nombre", "cantidad", "unidad", "proveedor", "es_de_maquila"]


class OperacionForm(forms.ModelForm):
    """A process step: optional short type plus optional free description.

    The type is optional (spec S10): the owner describes the step in
    their own words and ARANEA proposes a type later, from a later unit
    with the research agent. The position is managed with move up /
    move down, not with this form.
    """

    class Meta:
        model = Operacion
        fields = [
            "tipo",
            "descripcion",
            "ejecutada_por_tercero",
            "datos_aproximados",
        ]
        labels = {
            "tipo": "Tipo (opcional)",
            "descripcion": "Descripción",
        }
        help_texts = {
            "tipo": (
                "Puedes dejarlo vacío: ARANEA propondrá el tipo a partir "
                "de la descripción."
            ),
        }
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 4})}


class ParametroForm(forms.ModelForm):
    """A measurable condition of a step; valor can be marked missing."""

    class Meta:
        model = Parametro
        fields = ["nombre", "unidad", "valor", "faltante"]
