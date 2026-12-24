"""Forms for DatosCol laboratory actions."""

from django import forms

from informes.models import EjecucionAnalisis


class InformeLaboratorioForm(forms.Form):
    archivo = forms.FileField(label="Informe PDF")

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        is_pdf = (
            archivo.name.lower().endswith(".pdf")
            and archivo.content_type == "application/pdf"
        )
        if is_pdf:
            archivo.seek(0)
            is_pdf = archivo.read(5) == b"%PDF-"
            archivo.seek(0)
        if not is_pdf:
            raise forms.ValidationError(
                "El archivo debe ser un PDF válido, con extensión .pdf y "
                "tipo de contenido application/pdf."
            )
        return archivo


class ResultadoAnaliticoForm(forms.Form):
    analito = forms.CharField(label="Analito")
    valor = forms.DecimalField(
        label="Valor", max_digits=14, decimal_places=6
    )
    unidad = forms.CharField(label="Unidad")
    metodo = forms.CharField(label="Método")
    tipo_ejecucion = forms.ChoiceField(
        label="Tipo de análisis",
        choices=(
            (EjecucionAnalisis.Tipo.COMPOSICION, "Composición"),
            (EjecucionAnalisis.Tipo.ATRIBUTOS, "Atributos"),
        ),
        initial=EjecucionAnalisis.Tipo.COMPOSICION,
    )
