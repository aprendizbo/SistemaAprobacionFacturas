import logging

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from facturas.models import (
    Factura,
    SolicitudAprobacion,
    AsignacionAprobador,
    DocumentoRespuesta,
    RegistroAuditoria,
)

from facturas.forms import validar_documentos
from facturas.services.plazos import calcular_fecha_limite

from facturas.services.notificaciones import (
    notificar_nueva_factura,
    notificar_decision_aprobacion,
)


logger = logging.getLogger(__name__)
Usuario = get_user_model()


@transaction.atomic
def crear_solicitud_aprobacion(factura, usuario_responsable=None):
    """
    Crea una solicitud de aprobación para una factura.
    Asigna únicamente a los aprobadores activos del área destino de la factura.
    """
    if factura.eliminada_logicamente:
        raise ValueError(
            "No se puede enviar a aprobación una factura eliminada."
        )

    if not factura.pk:
        raise ValueError(
            "La factura debe estar guardada antes de enviarla a aprobación."
        )

    if SolicitudAprobacion.objects.filter(
        factura=factura,
        estado=SolicitudAprobacion.Estado.PENDIENTE,
    ).exists():
        raise ValueError(
            "La factura ya tiene una solicitud de aprobación pendiente."
        )

    aprobadores = Usuario.objects.filter(
        perfil="APROBADOR",
        is_active=True,
    )

    if factura.area_id:
        aprobadores = aprobadores.filter(area_id=factura.area_id)

    aprobadores = aprobadores.order_by("id")

    if not aprobadores.exists():
        if factura.area:
            raise ValueError(
                f"No hay usuarios activos con perfil Aprobador asignados al área "
                f"{factura.area.sigla} - {factura.area.nombre}."
            )
        raise ValueError(
            "No hay usuarios activos con perfil de aprobador."
        )

    fecha_asignacion = timezone.now()

    fecha_limite = calcular_fecha_limite(
        fecha_inicio=fecha_asignacion,
        dias_habiles=3,
    )

    ultimo_intento = (
        SolicitudAprobacion.objects.filter(factura=factura)
        .order_by("-numero_intento")
        .values_list("numero_intento", flat=True)
        .first()
    )

    numero_intento = (ultimo_intento or 0) + 1

    solicitud = SolicitudAprobacion.objects.create(
        factura=factura,
        numero_intento=numero_intento,
        estado=SolicitudAprobacion.Estado.PENDIENTE,
        fecha_asignacion=fecha_asignacion,
        fecha_limite=fecha_limite,
    )

    asignaciones = [
        AsignacionAprobador(
            solicitud=solicitud,
            aprobador=aprobador,
        )
        for aprobador in aprobadores
    ]

    AsignacionAprobador.objects.bulk_create(asignaciones)

    RegistroAuditoria.objects.create(
        usuario=usuario_responsable,
        factura=factura,
        accion=RegistroAuditoria.Accion.CREACION,
        objeto_tipo="SolicitudAprobacion",
        objeto_id=str(solicitud.pk),
        descripcion=(
            f"Se creó la solicitud de aprobación número "
            f"{numero_intento} para la factura "
            f"{factura.numero_factura}."
        ),
        datos={
            "numero_intento": numero_intento,
            "area": factura.area.sigla if factura.area else None,
            "fecha_asignacion": fecha_asignacion.isoformat(),
            "fecha_limite": fecha_limite.isoformat(),
            "aprobadores_asignados": aprobadores.count(),
        },
    )

    notificar_nueva_factura(
        solicitud,
        usuario_responsable=usuario_responsable,
    )

    return solicitud


def decidir_solicitud_aprobacion(
    solicitud_id,
    aprobador,
    decision,
    comentario,
    documento_respuesta=None,
):
    """
    Registra la decisión de un aprobador.
    Exige comentario obligatorio tanto para aprobar como para rechazar.
    Conserva el documento original de la factura sin requerir archivos nuevos.
    """
    nombre_archivo_guardado = None

    try:
        with transaction.atomic():
            if (
                not aprobador
                or not aprobador.is_authenticated
                or not aprobador.is_active
                or aprobador.perfil != "APROBADOR"
            ):
                raise ValidationError(
                    "El usuario no tiene permisos para aprobar facturas."
                )

            if not isinstance(decision, str):
                raise ValidationError(
                    "La decisión indicada no es válida."
                )

            decision = decision.strip().upper()

            if decision not in ("APROBADA", "RECHAZADA"):
                raise ValidationError(
                    "La decisión indicada no es válida."
                )

            if not isinstance(comentario, str) or not comentario.strip():
                etiqueta_motivo = (
                    "motivo de aprobado"
                    if decision == "APROBADA"
                    else "motivo del rechazo"
                )
                raise ValidationError(
                    f"Debes diligenciar los comentarios del {etiqueta_motivo}."
                )

            comentario = comentario.strip()

            if documento_respuesta is not None:
                validar_documentos([documento_respuesta])

            solicitud = (
                SolicitudAprobacion.objects
                .select_for_update()
                .select_related("factura")
                .filter(pk=solicitud_id)
                .first()
            )

            if solicitud is None:
                raise ValidationError(
                    "La solicitud de aprobación no existe."
                )

            if solicitud.estado != SolicitudAprobacion.Estado.PENDIENTE:
                raise ValidationError(
                    "Esta solicitud ya fue resuelta o dejó de estar pendiente."
                )

            if not AsignacionAprobador.objects.filter(
                solicitud=solicitud,
                aprobador=aprobador,
            ).exists():
                raise ValidationError(
                    "El usuario no está asignado a esta solicitud."
                )

            fecha_decision = timezone.now()

            if fecha_decision > solicitud.fecha_limite:
                raise ValidationError(
                    "El plazo de aprobación ha vencido."
                )

            factura = solicitud.factura

            if factura.eliminada_logicamente:
                raise ValidationError(
                    "No se puede decidir una factura eliminada."
                )

            datos_auditoria = {
                "decision": decision,
                "comentario": comentario,
                "numero_intento": solicitud.numero_intento,
                "fecha_decision": fecha_decision.isoformat(),
            }

            if documento_respuesta is not None:
                documento = DocumentoRespuesta(
                    solicitud=solicitud,
                    cargado_por=aprobador,
                    nombre_original=documento_respuesta.name,
                )
                documento.archivo.save(
                    documento_respuesta.name,
                    documento_respuesta,
                    save=False,
                )
                nombre_archivo_guardado = documento.archivo.name
                documento.save()
                datos_auditoria["documento_respuesta_id"] = documento.pk
                datos_auditoria["documento_respuesta"] = documento.nombre_original

            solicitud.estado = decision
            solicitud.fecha_decision = fecha_decision
            solicitud.decidido_por = aprobador
            solicitud.comentario = comentario

            solicitud.save(
                update_fields=[
                    "estado",
                    "fecha_decision",
                    "decidido_por",
                    "comentario",
                ]
            )

            if decision == "APROBADA":
                factura.estado = Factura.Estado.APROBADA
                accion = RegistroAuditoria.Accion.APROBACION
                descripcion = (
                    f"La factura {factura.numero_factura} "
                    f"fue aprobada por {aprobador.username}."
                )
            else:
                factura.estado = Factura.Estado.RECHAZADA
                accion = RegistroAuditoria.Accion.RECHAZO
                descripcion = (
                    f"La factura {factura.numero_factura} "
                    f"fue rechazada por {aprobador.username} "
                    f"y devuelta con el mismo documento para corrección."
                )

            factura.save(
                update_fields=[
                    "estado",
                    "fecha_actualizacion",
                ]
            )

            RegistroAuditoria.objects.create(
                usuario=aprobador,
                factura=factura,
                accion=accion,
                objeto_tipo="SolicitudAprobacion",
                objeto_id=str(solicitud.pk),
                descripcion=descripcion,
                datos=datos_auditoria,
            )

            notificar_decision_aprobacion(
                solicitud,
                usuario_responsable=aprobador,
            )

        return solicitud

    except Exception:
        if nombre_archivo_guardado:
            try:
                default_storage.delete(nombre_archivo_guardado)
            except Exception:
                logger.exception(
                    "No fue posible eliminar el documento de respuesta "
                    "residual: %s",
                    nombre_archivo_guardado,
                )

        raise