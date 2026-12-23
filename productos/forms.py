"""Forms for the product, formula and process screens (spec S3, S4)."""

from django import forms

from productos.models import Ingrediente, Operacion, Parametro, Producto


class ProductoForm(forms.ModelForm):
    """Nombre, food or drink category and commercial goal (spec S4)."""

    class Meta:
        model = Producto
        fields = ["nombre", "categoria", "objetivo"]


class IngredienteForm(forms.ModelForm):
    """Nombre required; cantidad, unidad and proveedor optional."""

    class Meta:
        model = Ingrediente
        fields = ["nombre", "cantidad", "unidad", "proveedor", "es_de_maquila"]


class OperacionForm(forms.ModelForm):
    """A process step; the position is managed with move up / move down."""

    class Meta:
        model = Operacion
        fields = ["tipo", "ejecutada_por_tercero", "datos_aproximados"]


class ParametroForm(forms.ModelForm):
    """A measurable condition of a step; valor can be marked missing."""

    class Meta:
        model = Parametro
        fields = ["nombre", "unidad", "valor", "faltante"]
