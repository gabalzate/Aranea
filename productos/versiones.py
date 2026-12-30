"""Copy inputs only; the caller holds the product lock until commit."""

from datetime import date

from django.http import Http404

from composicion.models import ContenidoCompuesto
from productos.models import Ingrediente, Operacion, Parametro, Version


def crear_borrador(origen):
    def insumos(registros):
        # Fail closed rather than silently omitting a mismatched input.
        for registro in registros:
            if registro.empresa_id != origen.empresa_id:
                raise Http404
            yield registro

    nueva = Version.objects.create(
        producto=origen.producto,
        empresa_id=origen.empresa_id,
        version_origen=origen,
        numero=origen.numero + 1,
        fecha=date.today(),
    )
    for ingrediente in insumos(origen.ingredientes.order_by("pk")):
        copia = Ingrediente.objects.create(
            version=nueva,
            empresa_id=ingrediente.empresa_id,
            nombre=ingrediente.nombre,
            cantidad=ingrediente.cantidad,
            unidad=ingrediente.unidad,
            proveedor=ingrediente.proveedor,
            es_de_maquila=ingrediente.es_de_maquila,
        )
        for contenido in insumos(ingrediente.contenidos_compuestos.order_by("pk")):
            ContenidoCompuesto.objects.create(
                ingrediente=copia,
                empresa_id=contenido.empresa_id,
                compuesto_id=contenido.compuesto_id,
                fraccion=contenido.fraccion,
                procedencia=contenido.procedencia,
                supuestos=contenido.supuestos,
            )
    for paso in insumos(origen.operaciones.order_by("orden", "pk")):
        nuevo = Operacion.objects.create(
            version=nueva,
            empresa_id=paso.empresa_id,
            tipo=paso.tipo,
            descripcion=paso.descripcion,
            orden=paso.orden,
            ejecutada_por_tercero=paso.ejecutada_por_tercero,
            datos_aproximados=paso.datos_aproximados,
        )
        for parametro in insumos(paso.parametros.order_by("pk")):
            Parametro.objects.create(
                operacion=nuevo,
                empresa_id=parametro.empresa_id,
                nombre=parametro.nombre,
                unidad=parametro.unidad,
                valor=parametro.valor,
                faltante=parametro.faltante,
            )
    return nueva
