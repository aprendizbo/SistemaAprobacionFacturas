from django.urls import path

from facturas.views import (
    notificaciones_view,
    marcar_notificacion_leida,
    abrir_notificacion,
    detalle_factura,
    cargar_factura,
    listado_facturas,
)

urlpatterns = [
    path(
        "notificaciones/",
        notificaciones_view,
        name="notificaciones",
    ),
    path(
        "notificaciones/<int:notificacion_id>/marcar-leida/",
        marcar_notificacion_leida,
        name="marcar_notificacion_leida",
    ),
    path(
        "notificaciones/<int:notificacion_id>/abrir/",
        abrir_notificacion,
        name="abrir_notificacion",
    ),
    path(
        "factura/<int:factura_id>/",
        detalle_factura,
        name="detalle_factura",
    ),
    path(
        "cargar/",
        cargar_factura,
        name="cargar_factura",
    ),
    path(
        "listado/",
        listado_facturas,
        name="listado_facturas",
    ),
]