from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q

from facturas.models import (
    NotificacionCorreo,
    NotificacionInterna,
    RegistroAuditoria,
    SolicitudAprobacion,
)
from facturas.services.cola_correos import calcular_fecha_programada

Usuario = get_user_model()


def _obtener_destinatarios_nueva_factura(solicitud):
    factura = solicitud.factura
    filtro_aprobadores = Q(is_active=True, perfil="APROBADOR")

    if factura.area_id:
        filtro_aprobadores &= Q(area_id=factura.area_id)

    return (
        Usuario.objects.filter(
            filtro_aprobadores | Q(is_active=True, perfil="SEGUIMIENTO")
        )
        .distinct()
        .order_by("id")
    )


def _obtener_destinatarios_decision(factura):
    return (
        Usuario.objects.filter(
            Q(pk=factura.cargada_por_id, is_active=True)
            | Q(is_active=True, perfil="SEGUIMIENTO")
        )
        .distinct()
        .order_by("id")
    )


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
    destinatarios = _obtener_destinatarios_nueva_factura(solicitud)
    area_txt = f" para el área {factura.area.sigla} - {factura.area.nombre}" if factura.area else ""

    return _registrar_notificaciones(
        solicitud=solicitud,
        destinatarios=destinatarios,
        tipo_interno=NotificacionInterna.Tipo.NUEVA_FACTURA,
        titulo="Nueva factura pendiente de aprobación",
        mensaje=(
            f"La factura {factura.numero_factura}, del proveedor "
            f"{factura.proveedor}{area_txt}, está pendiente de revisión "
            f"(intento #{solicitud.numero_intento})."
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
        mensaje = (
            f"La factura {factura.numero_factura} ha sido aprobada. "
            f"Observación: {solicitud.comentario}"
            if solicitud.comentario
            else f"La factura {factura.numero_factura} ha sido aprobada."
        )

    elif solicitud.estado == SolicitudAprobacion.Estado.RECHAZADA:
        tipo_interno = NotificacionInterna.Tipo.FACTURA_RECHAZADA
        tipo_correo = NotificacionCorreo.Tipo.FACTURA_RECHAZADA
        titulo = "Factura rechazada"
        asunto = f"Factura rechazada: {factura.numero_factura}"
        mensaje = (
            f"La factura {factura.numero_factura} ha sido rechazada. "
            f"Observación: {solicitud.comentario}"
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