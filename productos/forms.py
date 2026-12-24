"""Forms for the product, formula and process screens (spec S3, S4)."""

from django import forms

from productos.models import Ingrediente, Operacion, Parametro, Producto


class ProductoForm(forms.ModelForm):
    """Nombre, food or drink category and commercial goal (spec S4)."""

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


class ParametroForm(forms.ModelForm):
    """A measurable condition of a step; valor can be marked missing."""

    class Meta:
        model = Parametro
        fields = ["nombre", "unidad", "valor", "faltante"]
