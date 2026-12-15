from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from facturas.models import (
    Factura,
    SolicitudAprobacion,
    AsignacionAprobador,
    RegistroAuditoria,
)

from facturas.services.plazos import calcular_fecha_limite

from facturas.services.notificaciones import (
    notificar_nueva_factura,
    notificar_decision_aprobacion,
)


Usuario = get_user_model()


@transaction.atomic
def crear_solicitud_aprobacion(factura, usuario_responsable=None):
    """
    Crea una solicitud de aprobación para una factura.

    - Busca todos los usuarios activos con perfil APROBADOR.
    - Calcula el plazo de tres días hábiles.
    - Registra una asignación para cada aprobador.
    - Guarda el evento en auditoría.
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
        estado=SolicitudAprobacion.Estado.PENDIENTE
    ).exists():
        raise ValueError(
            "La factura ya tiene una solicitud de aprobación pendiente."
        )

    aprobadores = Usuario.objects.filter(
        perfil="APROBADOR",
        is_active=True
    ).order_by("id")

    if not aprobadores.exists():
        raise ValueError(
            "No hay usuarios activos con perfil de aprobador."
        )

    fecha_asignacion = timezone.now()

    fecha_limite = calcular_fecha_limite(
        fecha_inicio=fecha_asignacion,
        dias_habiles=3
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
        fecha_limite=fecha_limite
    )

    asignaciones = [
        AsignacionAprobador(
            solicitud=solicitud,
            aprobador=aprobador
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
            f"Se creó la solicitud de aprobación "
            f"número {numero_intento} para la factura "
            f"{factura.numero_factura}."
        ),
        datos={
            "numero_intento": numero_intento,
            "fecha_asignacion": fecha_asignacion.isoformat(),
            "fecha_limite": fecha_limite.isoformat(),
            "aprobadores_asignados": aprobadores.count()
        }
    )

    notificar_nueva_factura(
        solicitud,
        usuario_responsable=usuario_responsable,
    )

    return solicitud


@transaction.atomic
def decidir_solicitud_aprobacion(
    solicitud_id,
    aprobador,
    decision,
    comentario=""
):
    """
    Registra la decisión de un aprobador.

    Solo permite decidir a usuarios activos asignados
    a la solicitud y mientras esta siga pendiente.
    """

    if not aprobador.is_active or aprobador.perfil != "APROBADOR":
        raise ValueError(
            "El usuario no tiene permisos para aprobar facturas."
        )

    solicitud = (
        SolicitudAprobacion.objects
        .select_for_update()
        .select_related("factura")
        .filter(pk=solicitud_id)
        .first()
    )

    if solicitud is None:
        raise ValueError("La solicitud de aprobación no existe.")

    if not AsignacionAprobador.objects.filter(
        solicitud=solicitud,
        aprobador=aprobador
    ).exists():
        raise ValueError(
            "El usuario no está asignado a esta solicitud."
        )

    if solicitud.estado != SolicitudAprobacion.Estado.PENDIENTE:
        raise ValueError(
            "Esta solicitud ya fue resuelta o dejó de estar pendiente."
        )

    if timezone.now() > solicitud.fecha_limite:
        raise ValueError(
            "El plazo de aprobación ha vencido."
        )

    decision = decision.upper().strip()

    if decision not in ("APROBADA", "RECHAZADA"):
        raise ValueError("La decisión indicada no es válida.")

    comentario = comentario.strip()

    if decision == "RECHAZADA" and not comentario:
        raise ValueError(
            "Debes escribir un comentario para rechazar la factura."
        )

    fecha_decision = timezone.now()

    solicitud.estado = decision
    solicitud.fecha_decision = fecha_decision
    solicitud.decidido_por = aprobador
    solicitud.comentario = comentario
    solicitud.save(
        update_fields=[
            "estado",
            "fecha_decision",
            "decidido_por",
            "comentario"
        ]
    )

    factura = solicitud.factura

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
            f"y devuelta al cargador para corrección."
        )

    factura.save(update_fields=["estado", "fecha_actualizacion"])

    RegistroAuditoria.objects.create(
        usuario=aprobador,
        factura=factura,
        accion=accion,
        objeto_tipo="SolicitudAprobacion",
        objeto_id=str(solicitud.pk),
        descripcion=descripcion,
        datos={
            "decision": decision,
            "comentario": comentario,
            "numero_intento": solicitud.numero_intento,
            "fecha_decision": fecha_decision.isoformat()
        }
    )

    notificar_decision_aprobacion(
        solicitud,
        usuario_responsable=aprobador,
    )

    return solicitud