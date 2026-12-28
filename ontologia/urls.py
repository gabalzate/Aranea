"""Routes for the superuser-only ontology workshop."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.taller, name="ontologia_taller"),
    path(
        "exportar/<str:formato>/",
        views.descargar_ontologia,
        name="ontologia_exportar",
    ),
    path("grafo/", views.grafo, name="ontologia_grafo"),
    path("grafo/datos.json", views.grafo_datos, name="ontologia_grafo_datos"),
    path("conceptos/<int:pk>/", views.concepto_detail, name="ontologia_concepto"),
    path(
        "conceptos/<int:pk>/retirar/",
        views.concepto_retirar,
        name="ontologia_concepto_retirar",
    ),
    path("propuestas/", views.propuestas_queue, name="ontologia_propuestas"),
    path(
        "propuestas/<int:pk>/aceptar/",
        views.propuesta_aceptar,
        name="ontologia_propuesta_aceptar",
    ),
    path(
        "propuestas/<int:pk>/fusionar/",
        views.propuesta_fusionar,
        name="ontologia_propuesta_fusionar",
    ),
    path(
        "propuestas/<int:pk>/rechazar/",
        views.propuesta_rechazar,
        name="ontologia_propuesta_rechazar",
    ),
    path(
        "contradicciones/",
        views.contradicciones_queue,
        name="ontologia_contradicciones",
    ),
    path(
        "contradicciones/<int:pk>/resolver/",
        views.contradiccion_resolver,
        name="ontologia_contradiccion_resolver",
    ),
    path("versiones/", views.versiones_list, name="ontologia_versiones"),
    path(
        "versiones/<int:pk>/certificar/",
        views.version_certificar,
        name="ontologia_version_certificar",
    ),
    path("preguntas/", views.preguntas_runner, name="ontologia_preguntas"),
]
