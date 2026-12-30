"""Owner diagnosis and superuser-only DatosCol review routes."""

from django.urls import path

from . import views

urlpatterns = [
    path("consumo/", views.panel_consumo, name="panel_consumo"),
    path("motor/", views.motor_estado, name="motor_estado"),
    path("motor/iniciar/", views.motor_iniciar, name="motor_iniciar"),
    path("productos/", views.producto_seguimiento, name="producto_seguimiento"),
    path(
        "versiones/<int:pk>/solicitar/",
        views.request_diagnosis,
        name="solicitar_diagnostico",
    ),
    path(
        "ejecuciones/<int:pk>/",
        views.execution_detail,
        name="ejecucion_detail",
    ),
    path("revisiones/<int:pk>/piloto/<str:accion>/", views.revision_piloto, name="revision_piloto"),
    path("revisiones/", views.review_queue, name="review_queue"),
    path(
        "revisiones/<int:pk>/",
        views.review_detail,
        name="review_detail",
    ),
    path(
        "revisiones/<int:pk>/iniciar/",
        views.review_start,
        name="review_start",
    ),
    path(
        "revisiones/<int:pk>/devolver/",
        views.review_return,
        name="review_return",
    ),
    path(
        "revisiones/<int:pk>/publicar/",
        views.review_publish,
        name="review_publish",
    ),
    path(
        "revisiones/<int:pk>/aseveraciones/<int:assertion_pk>/capas/",
        views.review_layers,
        name="review_layers",
    ),
    path(
        "revisiones/<int:pk>/aseveraciones/<int:assertion_pk>/capa/",
        views.review_layer,
        name="review_layer",
    ),
    path(
        "revisiones/<int:pk>/aseveraciones/<int:assertion_pk>/texto/",
        views.review_assertion_edit,
        name="review_assertion_edit",
    ),
]
