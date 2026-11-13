
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from facturas.services.cola_correos import calcular_fecha_programada

from facturas.models import (
    SolicitudAprobacion,
    NotificacionInterna,
    NotificacionCorreo,
    RegistroAuditoria,
)

Usuario = get_user_model()


def _obtener_destinatarios_nueva_factura():
    return Usuario.objects.filter(
        is_active=True,
        perfil__in=["APROBADOR", "SEGUIMIENTO"],
    ).order_by("id")


def _obtener_destinatarios_decision(factura):
    return Usuario.objects.filter(
        Q(pk=factura.cargada_por_id, is_active=True)
        | Q(is_active=True, perfil="SEGUIMIENTO")
    ).order_by("id")


@transaction.atomic
def _registrar_notificaciones(
    solicitud,
    destinatarios,
    tipo_interno,
    titulo,
    mensaje,
    tipo_correo,
    asunto,
    usuario_responsable=None,
):
    factura = solicitud.factura
    notificaciones_creadas = 0
    correos_creados = 0
    destinatarios_notificados = []

    datos = {
        "factura_id": factura.pk,
        "solicitud_id": solicitud.pk,
        "numero_intento": solicitud.numero_intento,
    }

    for destinatario in destinatarios:

        notificacion, creada = NotificacionInterna.objects.get_or_create(
            destinatario=destinatario,
            solicitud=solicitud,
            tipo=tipo_interno,
            defaults={
                "factura": factura,
                "titulo": titulo,
                "mensaje": mensaje,
                "datos": datos,
            },
        )

        if creada:
            notificaciones_creadas += 1

        correo_creado = False

        if destinatario.email:
            correo, correo_creado = NotificacionCorreo.objects.get_or_create(
                destinatario=destinatario,
                solicitud=solicitud,
                tipo=tipo_correo,
                defaults={
                    "factura": factura,
                    "correo_destino": destinatario.email,
                    "asunto": asunto,
                    "estado": NotificacionCorreo.Estado.PENDIENTE,
                    "fecha_programada": calcular_fecha_programada(),
                },
            )

            if correo_creado:
                correos_creados += 1

        if creada or correo_creado:
            destinatarios_notificados.append(destinatario.pk)

    if notificaciones_creadas or correos_creados:
        RegistroAuditoria.objects.create(
            usuario=usuario_responsable,
            factura=factura,
            accion=RegistroAuditoria.Accion.NOTIFICACION,
            objeto_tipo="Notificacion",
            objeto_id=str(solicitud.pk),
            descripcion=(
                f"Se generaron notificaciones para la factura "
                f"{factura.numero_factura}."
            ),
            datos={
                **datos,
                "destinatarios": destinatarios_notificados,
                "notificaciones_internas_creadas": notificaciones_creadas,
                "correos_pendientes_creados": correos_creados,
            },
        )

    return {
        "notificaciones_creadas": notificaciones_creadas,
        "correos_creados": correos_creados,
    }


@transaction.atomic
def notificar_nueva_factura(solicitud, usuario_responsable=None):
    factura = solicitud.factura
    destinatarios = _obtener_destinatarios_nueva_factura()

    return _registrar_notificaciones(
        solicitud=solicitud,
        destinatarios=destinatarios,
        tipo_interno=NotificacionInterna.Tipo.NUEVA_FACTURA,
        titulo="Nueva factura pendiente de aprobaciÃ³n",
        mensaje=(
            f"La factura {factura.numero_factura}, del proveedor "
            f"{factura.proveedor}, estÃ¡ pendiente de revisiÃ³n."
        ),
        tipo_correo=NotificacionCorreo.Tipo.NUEVA_FACTURA,
        asunto=f"Nueva factura pendiente: {factura.numero_factura}",
        usuario_responsable=usuario_responsable,
    )


@transaction.atomic
def notificar_decision_aprobacion(solicitud, usuario_responsable=None):
    factura = solicitud.factura

    if solicitud.estado == SolicitudAprobacion.Estado.APROBADA:
        tipo_interno = NotificacionInterna.Tipo.FACTURA_APROBADA
        tipo_correo = NotificacionCorreo.Tipo.FACTURA_APROBADA
        titulo = "Factura aprobada"
        asunto = f"Factura aprobada: {factura.numero_factura}"
        mensaje = f"La factura {factura.numero_factura} ha sido aprobada."

    elif solicitud.estado == SolicitudAprobacion.Estado.RECHAZADA:
        tipo_interno = NotificacionInterna.Tipo.FACTURA_RECHAZADA
        tipo_correo = NotificacionCorreo.Tipo.FACTURA_RECHAZADA
        titulo = "Factura rechazada"
        asunto = f"Factura rechazada: {factura.numero_factura}"
        mensaje = (
            f"La factura {factura.numero_factura} ha sido rechazada. "
            f"ObservaciÃ³n: {solicitud.comentario}"
        )

    else:
        raise ValueError(
            "Solo se pueden notificar decisiones aprobadas o rechazadas."
        )

    destinatarios = _obtener_destinatarios_decision(factura)

    return _registrar_notificaciones(
        solicitud=solicitud,
        destinatarios=destinatarios,
        tipo_interno=tipo_interno,
        titulo=titulo,
        mensaje=mensaje,
        tipo_correo=tipo_correo,
        asunto=asunto,
        usuario_responsable=usuario_responsable,
    )



