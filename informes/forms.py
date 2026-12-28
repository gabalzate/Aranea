"""Server-side validation for DatosCol review actions."""

from django import forms

from .models import Aseveracion


class ReviewLayerForm(forms.Form):
    capa = forms.ChoiceField(
        choices=(
            ("bibliografica", "Bibliográfica"),
            ("estructural", "Estructural"),
            ("mecanistica", "Mecanística"),
        )
    )
    estado = forms.ChoiceField(choices=Aseveracion.Revision.choices)


class ReviewLayersForm(forms.Form):
    revision_bibliografica = forms.ChoiceField(
        choices=Aseveracion.Revision.choices,
        error_messages={
            "invalid_choice": "Selecciona un estado de revisión válido.",
        },
    )
    revision_estructural = forms.ChoiceField(
        choices=Aseveracion.Revision.choices,
        error_messages={
            "invalid_choice": "Selecciona un estado de revisión válido.",
        },
    )
    revision_mecanistica = forms.ChoiceField(
        choices=Aseveracion.Revision.choices,
        error_messages={
            "invalid_choice": "Selecciona un estado de revisión válido.",
        },
    )


class AssertionEditForm(forms.Form):
    texto = forms.CharField(widget=forms.Textarea)
    motivo = forms.CharField(widget=forms.Textarea)


class ReturnRevisionForm(forms.Form):
    motivo = forms.CharField(widget=forms.Textarea)
