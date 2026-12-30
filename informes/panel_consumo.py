"""Superuser report: one page of products, their runs and measured attempts."""

from django import forms
from django.core.paginator import Paginator
from django.db.models import F

from productos.models import Producto
from telemetria.models import IntentoCosto
from telemetria.seleccion import modelos_disponibles

from .models import EjecucionAnalisis


class ModeloForm(forms.Form):
    modelo = forms.ChoiceField(label="Modelo registrado", required=False)
    nuevo = forms.CharField(label="O indica un ID nuevo", required=False, strip=False, max_length=128)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["modelo"].choices = [("", "Selecciona un modelo")] + [
            (nombre, nombre) for nombre in modelos_disponibles()
        ]

    def clean(self):
        data = super().clean()
        if not self.errors and bool(data["modelo"]) == bool(data["nuevo"]):
            raise forms.ValidationError("Selecciona un modelo o indica un ID nuevo, no ambos.")
        return data


METRICAS = ("tokens_entrada", "tokens_salida", "tokens_totales", "duracion_ms")


def consumo_por_producto(numero):
    productos = Producto.objects.values("id", "nombre", "empresa__nombre").order_by("-pk")
    pagina = Paginator(productos, 30).get_page(numero)
    por_producto = {}
    for producto in pagina:
        por_producto[producto["id"]] = producto
        producto.update(ejecuciones=[], costos={}, parcial=False)
        producto.update(dict.fromkeys(METRICAS))

    tipos = EjecucionAnalisis.Tipo
    ejecuciones = EjecucionAnalisis.objects.filter(
        version__producto_id__in=por_producto.keys(), tipo__in=(tipos.DIAGNOSTICO, tipos.MEJORAS),
        empresa_id=F("version__empresa_id"), version__empresa_id=F("version__producto__empresa_id"),
    ).order_by("-version__numero", "-pk").values(
        "id", "version__producto_id", "version__numero", "tipo", "modelo_investigacion", "intentos",
    )
    por_ejecucion = {}
    for ejecucion in ejecuciones:
        producto = por_producto[ejecucion["version__producto_id"]]
        producto["ejecuciones"].append(ejecucion)
        por_ejecucion[ejecucion["id"]] = producto, ejecucion
        ejecucion["medidos"] = 0

    # Never join two collections or substitute zero for an entirely absent metric.
    intentos = IntentoCosto.objects.filter(
        ejecucion_id__in=por_ejecucion.keys(), empresa_id=F("ejecucion__empresa_id"),
    ).values("ejecucion_id", "parcial", "costo_api", "moneda", "estimado", *METRICAS)
    for intento in intentos.iterator():
        producto, ejecucion = por_ejecucion[intento["ejecucion_id"]]
        ejecucion["medidos"] += 1
        if intento["parcial"] is not False or intento["costo_api"] is None:
            producto["parcial"] = True
        if intento["costo_api"] is not None:
            costos = producto["costos"]
            clave = intento["moneda"], intento["estimado"]
            costos[clave] = costos.get(clave, 0) + intento["costo_api"]
        for campo in METRICAS:
            if intento[campo] is None:
                producto["parcial"] = True
            else:
                producto[campo] = (producto[campo] or 0) + intento[campo]

    for producto, ejecucion in por_ejecucion.values():
        if not ejecucion["medidos"] or ejecucion["medidos"] < ejecucion["intentos"]:
            producto["parcial"] = True
    for producto in pagina:
        producto["medido"] = bool(producto["costos"]) or any(
            producto[campo] is not None for campo in METRICAS
        )
    return pagina
