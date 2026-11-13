
from django.core.exceptions import ValidationError
from django.db import transaction

from facturas.models import (
    Factura,
    DocumentoFactura,
    RegistroAuditoria,
)

from facturas.services.aprobaciones import crear_solicitud_aprobacion


@transaction.atomic
def reenviar_factura(
    factura_id,
    usuario_responsable,
    datos_corregidos=None,
    documentos_nuevos=None,
):
    """
    Reenvía una factura rechazada para un nuevo intento de aprobación.

    Reglas:
    - Solo puede reenviar el cargador original o un administrador.
    - No permite reenviar facturas eliminadas.
    - Solo permite reenviar facturas rechazadas.
    - Conserva todos los documentos anteriores.
    - Vincula los nuevos documentos al nuevo intento.
    - Crea una nueva solicitud con sus aprobadores y plazo.
    - Registra el reenvío en auditoría.
    """

    if (
        not usuario_responsable.is_authenticated
        or not usuario_responsable.is_active
    ):
        raise ValidationError(
            "El usuario no tiene autorización para reenviar facturas."
        )

    factura = (
        Factura.objects
        .select_for_update()
        .filter(pk=factura_id)
        .first()
    )

    if factura is None:
        raise ValidationError("La factura solicitada no existe.")

    if factura.eliminada_logicamente:
        raise ValidationError(
            "No se puede reenviar una factura eliminada."
        )

    if usuario_responsable.perfil != "ADMINISTRADOR":
        if factura.cargada_por_id != usuario_responsable.pk:
            raise ValidationError(
                "Solo el cargador original o un administrador "
                "pueden reenviar esta factura."
            )

    if factura.estado != Factura.Estado.RECHAZADA:
        raise ValidationError(
            "Solo se pueden reenviar facturas rechazadas."
        )

    documentos_nuevos = list(documentos_nuevos or [])

    if not documentos_nuevos:
        raise ValidationError(
            "Debes adjuntar al menos un documento corregido."
        )

    solicitud_anterior = (
        factura.solicitudes_aprobacion
        .filter(estado="RECHAZADA")
        .order_by("-numero_intento")
        .first()
    )

    if solicitud_anterior is None:
        raise ValidationError(
            "No se encontró el intento de aprobación rechazado."
        )

    # Actualizar únicamente los campos autorizados.
    campos_permitidos = {
        "numero_factura",
        "proveedor",
        "fecha_emision",
        "fecha_vencimiento",
        "valor",
    }

    datos_corregidos = datos_corregidos or {}

    campos_modificados = {}

    for campo, valor in datos_corregidos.items():
        if campo not in campos_permitidos:
            raise ValidationError(
                f"No está permitido modificar el campo: {campo}."
            )

        valor_anterior = getattr(factura, campo)

        if valor_anterior != valor:
            setattr(factura, campo, valor)
            campos_modificados[campo] = {
                "anterior": str(valor_anterior),
                "nuevo": str(valor),
            }

    if factura.fecha_vencimiento < factura.fecha_emision:
        raise ValidationError(
            "La fecha de vencimiento no puede ser anterior "
            "a la fecha de emisión."
        )

    factura.full_clean(
        exclude=[
            "cargada_por",
            "estado",
            "fecha_creacion",
            "fecha_actualizacion",
            "eliminada_por",
            "fecha_eliminacion",
            "motivo_eliminacion",
            "estado_anterior_eliminacion",
        ]
    )

    factura.estado = Factura.Estado.PENDIENTE
    factura.save()

    # Crear el nuevo intento y asignar todos los aprobadores activos.
    nueva_solicitud = crear_solicitud_aprobacion(
        factura,
        usuario_responsable=usuario_responsable,
    )

    # Conservar los documentos anteriores y agregar los nuevos.
    archivos_guardados = []

    try:
        for archivo in documentos_nuevos:
            documento = DocumentoFactura(
                factura=factura,
                solicitud=nueva_solicitud,
                nombre_original=archivo.name,
            )

            documento.archivo.save(
                archivo.name,
                archivo,
                save=False,
            )

            archivos_guardados.append(documento.archivo.name)
            documento.save()

    except Exception:
        # La transacción revierte los registros.
        # Los archivos físicos se eliminan de forma compensatoria.
        for nombre in archivos_guardados:
            try:
                documento.archivo.storage.delete(nombre)
            except Exception:
                pass

        raise

    RegistroAuditoria.objects.create(
        usuario=usuario_responsable,
        factura=factura,
        accion=RegistroAuditoria.Accion.REENVIO,
        objeto_tipo="SolicitudAprobacion",
        objeto_id=str(nueva_solicitud.pk),
        descripcion=(
            f"La factura {factura.numero_factura} fue corregida "
            f"y reenviada para aprobación. "
            f"Intento anterior: {solicitud_anterior.numero_intento}. "
            f"Nuevo intento: {nueva_solicitud.numero_intento}."
        ),
        datos={
            "intento_anterior": solicitud_anterior.numero_intento,
            "solicitud_anterior_id": solicitud_anterior.pk,
            "nuevo_intento": nueva_solicitud.numero_intento,
            "nueva_solicitud_id": nueva_solicitud.pk,
            "documentos_nuevos": len(documentos_nuevos),
            "campos_modificados": campos_modificados,
        },
    )

    return nueva_solicitud