
from django.db import transaction
from django.utils import timezone

from facturas.models import (
    SolicitudAprobacion,
    Factura,
    NovedadFactura,
    RegistroAuditoria,
)


@transaction.atomic
def procesar_solicitudes_vencidas(fecha_actual=None):
    """
    Detecta solicitudes de aprobación vencidas y las procesa.

    Reglas:
    - Solo procesa solicitudes pendientes.
    - El vencimiento se determina por fecha_limite.
    - No procesa facturas eliminadas lógicamente.
    - Cambia la solicitud y la factura a VENCIDA.
    - Crea una novedad de factura sin respuesta.
    - Registra el evento en auditoría.
    - Evita crear novedades duplicadas para una misma solicitud.

    Retorna la cantidad de solicitudes vencidas procesadas.
    """

    if fecha_actual is None:
        fecha_actual = timezone.now()

    solicitudes = (
        SolicitudAprobacion.objects
        .select_for_update()
        .select_related("factura")
        .filter(
            estado=SolicitudAprobacion.Estado.PENDIENTE,
            fecha_limite__lt=fecha_actual,
            factura__eliminada_logicamente=False,
        )
        .order_by("fecha_limite")
    )

    cantidad_procesada = 0

    for solicitud in solicitudes:

        factura = solicitud.factura

        # Verificar nuevamente que la solicitud siga pendiente.
        if solicitud.estado != SolicitudAprobacion.Estado.PENDIENTE:
            continue

        # Marcar la solicitud como vencida.
        solicitud.estado = SolicitudAprobacion.Estado.VENCIDA
        solicitud.save(update_fields=["estado"])

        # Marcar la factura como vencida.
        factura.estado = Factura.Estado.VENCIDA
        factura.save(update_fields=["estado", "fecha_actualizacion"])

        # Crear una sola novedad por solicitud.
        novedad, creada = NovedadFactura.objects.get_or_create(
            solicitud=solicitud,
            tipo=NovedadFactura.Tipo.FACTURA_SIN_RESPUESTA,
            defaults={
                "factura": factura,
                "estado": NovedadFactura.Estado.ABIERTA,
                "descripcion": (
                    f"La factura {factura.numero_factura} "
                    f"no recibió respuesta dentro del plazo "
                    f"de aprobación de tres días hábiles. "
                    f"Corresponde al intento número "
                    f"{solicitud.numero_intento}."
                ),
            }
        )

        # Registrar el vencimiento en la auditoría.
        RegistroAuditoria.objects.create(
            usuario=None,
            factura=factura,
            accion=RegistroAuditoria.Accion.VENCIMIENTO,
            objeto_tipo="SolicitudAprobacion",
            objeto_id=str(solicitud.pk),
            descripcion=(
                f"La solicitud de aprobación número "
                f"{solicitud.numero_intento} de la factura "
                f"{factura.numero_factura} venció sin respuesta."
            ),
            datos={
                "numero_intento": solicitud.numero_intento,
                "fecha_limite": solicitud.fecha_limite.isoformat(),
                "fecha_procesamiento": fecha_actual.isoformat(),
                "novedad_creada": creada,
                "novedad_id": novedad.pk,
            }
        )

        cantidad_procesada += 1

    return cantidad_procesada
