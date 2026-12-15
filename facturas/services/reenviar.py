import logging

from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import transaction

from facturas.forms import validar_documentos
from facturas.models import (
    DocumentoFactura,
    Factura,
    RegistroAuditoria,
)
from facturas.services.aprobaciones import crear_solicitud_aprobacion


logger = logging.getLogger(__name__)

CAMPOS_PERMITIDOS_REENVIO = {
    "numero_factura",
    "proveedor",
    "area",
    "fecha_emision",
    "fecha_vencimiento",
    "valor",
}


@transaction.atomic
def reenviar_factura(
    factura_id,
    usuario_responsable,
    datos_corregidos,
    documentos_nuevos=None,
):
    """
    Corrige una factura rechazada y genera un nuevo intento de aprobación.
    - Permite modificar datos (incluida el área) y/o adjuntar nuevos soportes.
    - Conserva los documentos de intentos anteriores para trazabilidad.
    - Exige que exista al menos un cambio en datos o un documento nuevo.
    """
    if not usuario_responsable or not usuario_responsable.is_authenticated or not usuario_responsable.is_active:
        raise ValidationError("El usuario responsable no está habilitado.")

    factura = (
        Factura.objects.select_for_update()
        .select_related("area")
        .filter(pk=factura_id, eliminada_logicamente=False)
        .first()
    )

    if factura is None:
        raise ValidationError("La factura indicada no existe.")

    es_administrador = (
        usuario_responsable.is_superuser
        or usuario_responsable.perfil == "ADMINISTRADOR"
    )
    es_cargador_original = (
        usuario_responsable.perfil == "CARGADOR"
        and factura.cargada_por_id == usuario_responsable.pk
    )

    if not (es_administrador or es_cargador_original):
        raise ValidationError("No tienes permiso para reenviar esta factura.")

    if factura.estado != Factura.Estado.RECHAZADA:
        raise ValidationError("Solo se pueden reenviar facturas en estado Rechazada.")

    if not isinstance(datos_corregidos, dict):
        raise ValidationError("Los datos corregidos no tienen un formato válido.")

    campos_no_autorizados = set(datos_corregidos.keys()) - CAMPOS_PERMITIDOS_REENVIO
    if campos_no_autorizados:
        raise ValidationError("Se intentó modificar un campo no autorizado.")

    archivos = [a for a in (documentos_nuevos or []) if a is not None]
    if archivos:
        validar_documentos(archivos)

    cambios = {}
    campos_actualizar = []

    for campo in CAMPOS_PERMITIDOS_REENVIO:
        if campo not in datos_corregidos:
            continue

        valor_nuevo = datos_corregidos[campo]
        if isinstance(valor_nuevo, str):
            valor_nuevo = valor_nuevo.strip()

        valor_actual = getattr(factura, campo)

        if valor_actual != valor_nuevo:
            cambios[campo] = {
                "antes": str(valor_actual) if valor_actual is not None else None,
                "despues": str(valor_nuevo) if valor_nuevo is not None else None,
            }
            setattr(factura, campo, valor_nuevo)
            campos_actualizar.append(campo)

    if not cambios and not archivos:
        raise ValidationError(
            "Debes corregir al menos un dato de la factura o adjuntar un documento soporte nuevo antes de reenviar."
        )

    archivos_guardados = []

    try:
        factura.estado = Factura.Estado.PENDIENTE
        campos_actualizar.extend(["estado", "fecha_actualizacion"])
        factura.save(update_fields=list(dict.fromkeys(campos_actualizar)))

        RegistroAuditoria.objects.create(
            usuario=usuario_responsable,
            factura=factura,
            accion=RegistroAuditoria.Accion.REENVIO,
            objeto_tipo="Factura",
            objeto_id=str(factura.pk),
            descripcion=(
                f"La factura {factura.numero_factura} fue corregida y reenviada "
                f"a aprobación ({len(archivos)} documento(s) nuevo(s) adjunto(s))."
            ),
            datos={
                "cambios": cambios,
                "documentos_nuevos": len(archivos),
                "documentos_anteriores_conservados": True,
            },
        )

        solicitud = crear_solicitud_aprobacion(
            factura,
            usuario_responsable=usuario_responsable,
        )

        for archivo in archivos:
            documento = DocumentoFactura(
                factura=factura,
                solicitud=solicitud,
                nombre_original=archivo.name,
            )
            documento.archivo.save(
                archivo.name,
                archivo,
                save=False,
            )
            archivos_guardados.append(documento.archivo.name)
            documento.save()

        return solicitud

    except Exception:
        for ruta in archivos_guardados:
            try:
                default_storage.delete(ruta)
            except Exception:
                logger.exception(
                    "No fue posible eliminar el archivo residual tras fallo en reenvío: %s",
                    ruta,
                )
        raise