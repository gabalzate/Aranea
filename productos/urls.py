"""URLs for the product, formula and process screens (spec S3).

Every URL carries only opaque identifiers (primary keys) and every view
resolves its records through objects.for_user(request.user), so a URL of
one company returns 404 for a user of another (spec S5).
"""

from django.urls import path

from productos import views

urlpatterns = [
    path("", views.producto_list, name="producto_list"),
    path("new/", views.producto_create, name="producto_create"),
    path("<int:pk>/", views.version_detail, name="version_detail"),
    path(
        "<int:pk>/expediente/",
        views.producto_expediente,
        name="producto_expediente",
    ),
    path("<int:pk>/comparar/", views.version_compare, name="version_compare"),
    path(
        "<int:pk>/versiones/<int:version_pk>/modificar/",
        views.version_modificar,
        name="version_modificar",
    ),
    path(
        "<int:pk>/versiones/<int:version_pk>/",
        views.version_historial,
        name="version_historial",
    ),
    path("<int:pk>/edit/", views.producto_edit, name="producto_edit"),
    path(
        "<int:pk>/ingredientes/new/",
        views.ingrediente_create,
        name="ingrediente_create",
    ),
    path(
        "ingredientes/<int:pk>/edit/",
        views.ingrediente_edit,
        name="ingrediente_edit",
    ),
    path(
        "ingredientes/<int:pk>/delete/",
        views.ingrediente_delete,
        name="ingrediente_delete",
    ),
    path(
        "<int:pk>/operaciones/new/",
        views.operacion_create,
        name="operacion_create",
    ),
    path(
        "operaciones/<int:pk>/confirmar-tipo/",
        views.operacion_confirmar_tipo,
        name="operacion_confirmar_tipo",
    ),
    path(
        "operaciones/<int:pk>/edit/",
        views.operacion_edit,
        name="operacion_edit",
    ),
    path(
        "operaciones/<int:pk>/delete/",
        views.operacion_delete,
        name="operacion_delete",
    ),
    path(
        "operaciones/<int:pk>/move/<str:direction>/",
        views.operacion_move,
        name="operacion_move",
    ),
    path(
        "operaciones/<int:pk>/parametros/new/",
        views.parametro_create,
        name="parametro_create",
    ),
    path(
        "parametros/<int:pk>/edit/",
        views.parametro_edit,
        name="parametro_edit",
    ),
    path(
        "parametros/<int:pk>/delete/",
        views.parametro_delete,
        name="parametro_delete",
    ),
]
