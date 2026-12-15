import logging
import mimetypes
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render

from core.models import Area
from facturas.forms import (
    FacturaForm,
    ReenvioFacturaForm,
    validar_documentos,
)
from facturas.models import (
    AsignacionAprobador,
    DocumentoFactura,
    Factura,
    RegistroAuditoria,
    SolicitudAprobacion,
)
from facturas.permissions.acceso import (
    usuario_puede_ver_factura,
    facturas_visibles_para_usuario,
)
from facturas.services.aprobaciones import (
    crear_solicitud_aprobacion,
    decidir_solicitud_aprobacion,
)
from facturas.services.auditoria import registrar_auditoria
from facturas.services.reenviar import reenviar_factura


logger = logging.getLogger(__name__)


@login_required
@xframe_options_sameorigin
def ver_documento_factura(request, documento_id):
    documento = get_object_or_404(
        DocumentoFactura.objects.select_related("factura"),
        pk=documento_id,
    )

    if not usuario_puede_ver_factura(request.user, documento.factura):
        return HttpResponseForbidden(
            "No tienes permiso para visualizar este documento."
        )

    if not documento.archivo or not documento.archivo.storage.exists(documento.archivo.name):
        raise Http404("El archivo físico no se encuentra en el servidor.")

    nombre_archivo = documento.nombre_original or documento.archivo.name.split("/")[-1]
    content_type, _ = mimetypes.guess_type(nombre_archivo)
    if not content_type:
        content_type = "application/octet-stream"

    descargar = request.GET.get("descargar") == "1"

    return FileResponse(
        documento.archivo.open("rb"),
        content_type=content_type,
        as_attachment=descargar,
        filename=nombre_archivo,
    )


@login_required
def detalle_factura(request, factura_id):
    solicitudes = SolicitudAprobacion.objects.select_related(
        "decidido_por",
    ).prefetch_related(
        Prefetch(
            "aprobadores_asignados",
            queryset=AsignacionAprobador.objects.select_related(
                "aprobador",
            ),
        )
    )

    factura = get_object_or_404(
        Factura.objects.select_related(
            "area",
            "cargada_por",
            "eliminada_por",
        ).prefetch_related(
            "documentos",
            Prefetch(
                "solicitudes_aprobacion",
                queryset=solicitudes,
            ),
        ),
        pk=factura_id,
    )

    if not usuario_puede_ver_factura(request.user, factura):
        messages.error(
            request,
            "No tienes permiso para consultar el detalle de esta factura."
        )
        return redirect("dashboard")

    solicitud_pendiente = None
    if request.user.is_active and request.user.perfil == "APROBADOR":
        solicitud_pendiente = (
            SolicitudAprobacion.objects.filter(
                factura=factura,
                estado=SolicitudAprobacion.Estado.PENDIENTE,
                aprobadores_asignados__aprobador=request.user,
                fecha_limite__gte=timezone.now(),
            )
            .order_by("-numero_intento")
            .first()
        )

    if request.method == "POST" and solicitud_pendiente is not None:
        decision = request.POST.get("decision", "").strip().upper()
        comentario = request.POST.get("comentario", "").strip()

        try:
            decidir_solicitud_aprobacion(
                solicitud_id=solicitud_pendiente.pk,
                aprobador=request.user,
                decision=decision,
                comentario=comentario,
            )
            accion_txt = "aprobada" if decision == "APROBADA" else "rechazada"
            messages.success(
                request,
                f"La factura {factura.numero_factura} fue {accion_txt} correctamente.",
            )
            return redirect("detalle_factura", factura_id=factura.pk)
        except ValidationError as error:
            if hasattr(error, "messages"):
                for err in error.messages:
                    messages.error(request, err)
            else:
                messages.error(request, str(error))
        except Exception:
            logger.exception(
                "Error técnico al registrar decisión desde detalle de factura %s",
                factura.pk,
            )
            messages.error(
                request,
                "Ocurrió un error técnico al registrar la decisión. Intenta nuevamente.",
            )

    puede_ver_auditoria = (
        request.user.is_active
        and (
            request.user.is_superuser
            or request.user.perfil in ("ADMINISTRADOR", "CARGADOR")
        )
    )

    if puede_ver_auditoria:
        auditoria = RegistroAuditoria.objects.filter(
            factura=factura
        ).select_related(
            "usuario"
        ).order_by("-fecha_evento")
    else:
        auditoria = RegistroAuditoria.objects.none()

    puede_gestionar_rechazo = (
        request.user.is_active
        and not factura.eliminada_logicamente
        and factura.estado == Factura.Estado.RECHAZADA
        and (
            request.user.is_superuser
            or request.user.perfil == "ADMINISTRADOR"
            or (
                request.user.perfil == "CARGADOR"
                and factura.cargada_por_id == request.user.pk
            )
        )
    )

    contexto = {
        "factura": factura,
        "auditoria": auditoria,
        "puede_ver_auditoria": puede_ver_auditoria,
        "puede_reenviar": puede_gestionar_rechazo,
        "puede_finalizar": puede_gestionar_rechazo,
        "solicitud_pendiente": solicitud_pendiente,
    }

    return render(
        request,
        "facturas/detalle.html",
        contexto,
    )


@login_required
@require_POST
def finalizar_factura_view(request, factura_id):
    if not request.user.is_active:
        return HttpResponseForbidden("Tu cuenta no está habilitada.")

    motivo = request.POST.get("motivo_finalizacion", "").strip()
    if not motivo:
        messages.error(
            request,
            "Debes escribir el motivo de finalización para cerrar definitivamente la factura.",
        )
        return redirect("detalle_factura", factura_id=factura_id)

    with transaction.atomic():
        factura = get_object_or_404(
            Factura.objects.select_for_update(),
            pk=factura_id,
            eliminada_logicamente=False,
        )

        es_administrador = (
            request.user.is_superuser or request.user.perfil == "ADMINISTRADOR"
        )
        es_cargador_original = (
            request.user.perfil == "CARGADOR"
            and factura.cargada_por_id == request.user.pk
        )

        if not (es_administrador or es_cargador_original):
            return HttpResponseForbidden(
                "No tienes permiso para finalizar esta factura."
            )

        if factura.estado != Factura.Estado.RECHAZADA:
            messages.error(
                request,
                "Solo se pueden finalizar facturas que se encuentren en estado Rechazada.",
            )
            return redirect("detalle_factura", factura_id=factura.pk)

        intentos_realizados = SolicitudAprobacion.objects.filter(
            factura=factura
        ).count()

        factura.estado = Factura.Estado.FINALIZADA
        factura.save(update_fields=["estado", "fecha_actualizacion"])

        registrar_auditoria(
            usuario=request.user,
            accion=RegistroAuditoria.Accion.FINALIZACION,
            descripcion=(
                f"La factura {factura.numero_factura} fue finalizada definitivamente "
                f"tras {intentos_realizados} intento(s) de aprobación. Motivo: {motivo}"
            ),
            objeto=factura,
            factura=factura,
            datos={
                "estado_anterior": Factura.Estado.RECHAZADA,
                "estado_nuevo": Factura.Estado.FINALIZADA,
                "intentos_realizados": intentos_realizados,
                "motivo_finalizacion": motivo,
            },
            request=request,
        )

    messages.success(
        request,
        f"La factura {factura.numero_factura} fue finalizada y cerrada definitivamente.",
    )
    return redirect("detalle_factura", factura_id=factura.pk)


@login_required
def cargar_factura(request):
    if not request.user.is_active or request.user.perfil not in (
        "ADMINISTRADOR",
        "CARGADOR",
    ):
        return HttpResponseForbidden(
            "No tienes permisos para cargar facturas."
        )

    if request.method == "POST":
        formulario = FacturaForm(request.POST)
        archivos = request.FILES.getlist("documentos")
        archivos_guardados = []
        try:
            if not formulario.is_valid():
                raise ValidationError(
                    "Revisa los datos del formulario."
                )
            validar_documentos(archivos)
            with transaction.atomic():
                factura = formulario.save(commit=False)
                factura.cargada_por = request.user
                factura.save()
                solicitud = crear_solicitud_aprobacion(
                    factura,
                    usuario_responsable=request.user,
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
                    archivos_guardados.append(
                        documento.archivo.name
                    )
                    documento.save()

            messages.success(
                request,
                "La factura fue cargada y enviada correctamente a aprobación.",
            )
            return redirect(
                "detalle_factura",
                factura_id=factura.pk,
            )
        except (ValidationError, ValueError) as error:
            for nombre in archivos_guardados:
                try:
                    default_storage.delete(nombre)
                except Exception as ex:
                    logger.error(f"Error al eliminar archivo residual {nombre}: {ex}")

            if hasattr(error, "message_dict"):
                for campo, errores in error.message_dict.items():
                    for err in errores:
                        messages.error(request, f"{campo}: {err}")
            elif hasattr(error, "messages"):
                for err in error.messages:
                    messages.error(request, err)
            else:
                messages.error(request, str(error))

        except Exception as error:
            logger.error(f"Error técnico al cargar la factura: {error}", exc_info=True)
            for nombre in archivos_guardados:
                try:
                    default_storage.delete(nombre)
                except Exception as ex:
                    logger.error(f"Error al eliminar archivo residual {nombre}: {ex}")
            messages.error(request, "Ocurrió un error técnico al procesar la factura. Por favor, intenta nuevamente.")

    else:
        formulario = FacturaForm()

    contexto = {
        "formulario": formulario,
    }
    return render(request, "facturas/cargar_factura.html", contexto)


@login_required
def listado_facturas(request):
    if not request.user.is_active:
        return HttpResponseForbidden(
            "Tu cuenta no está habilitada."
        )

    facturas = facturas_visibles_para_usuario(request.user).select_related(
        "area"
    ).prefetch_related(
        "documentos"
    )

    facturas = facturas.filter(
        eliminada_logicamente=False
    )

    puede_filtrar_area = (
        request.user.is_superuser
        or request.user.perfil in ("ADMINISTRADOR", "CARGADOR", "SEGUIMIENTO")
    )
    area_seleccionada = request.GET.get("area", "").strip()

    if not puede_filtrar_area:
        if request.user.area_id:
            facturas = facturas.filter(area_id=request.user.area_id)
        else:
            facturas = facturas.none()
    elif area_seleccionada.isdigit():
        facturas = facturas.filter(area_id=int(area_seleccionada))

    busqueda = request.GET.get("buscar", "").strip()
    if busqueda:
        facturas = facturas.filter(
            Q(numero_factura__icontains=busqueda)
            | Q(proveedor__icontains=busqueda)
        )

    estado = request.GET.get("estado", "").strip()
    estados_validos = [
        opcion[0] for opcion in Factura.Estado.choices
        if opcion[0] != Factura.Estado.ELIMINADA
    ]
    if estado in estados_validos:
        facturas = facturas.filter(estado=estado)

    desde_texto = request.GET.get("desde", "").strip()
    hasta_texto = request.GET.get("hasta", "").strip()

    desde = parse_date(desde_texto) if desde_texto else None
    hasta = parse_date(hasta_texto) if hasta_texto else None

    if desde_texto and desde is None:
        messages.error(request, "La fecha inicial no tiene un formato válido.")
    if hasta_texto and hasta is None:
        messages.error(request, "La fecha final no tiene un formato válido.")

    if desde and hasta and desde > hasta:
        messages.error(request, "La fecha inicial no puede ser posterior a la fecha final.")
        desde = None
        hasta = None

    if desde:
        facturas = facturas.filter(fecha_creacion__date__gte=desde)
    if hasta:
        facturas = facturas.filter(fecha_creacion__date__lte=hasta)

    facturas = facturas.order_by("-fecha_creacion")
    areas = Area.objects.filter(activa=True).order_by("nombre")

    contexto = {
        "facturas": facturas,
        "busqueda": busqueda,
        "estado": estado,
        "desde": desde_texto,
        "hasta": hasta_texto,
        "estados_validos": Factura.Estado.choices,
        "areas": areas,
        "area_seleccionada": area_seleccionada,
        "puede_filtrar_area": puede_filtrar_area,
    }

    return render(request, "facturas/listado_facturas.html", contexto)


@login_required
def reenviar_factura_view(request, factura_id):
    if not request.user.is_active:
        return HttpResponseForbidden(
            "Tu cuenta no está habilitada."
        )

    factura = get_object_or_404(
        Factura,
        pk=factura_id,
        eliminada_logicamente=False,
    )

    es_administrador = (
        request.user.is_superuser or request.user.perfil == "ADMINISTRADOR"
    )
    es_cargador_original = (
        request.user.perfil == "CARGADOR"
        and factura.cargada_por_id == request.user.pk
    )

    if not (es_administrador or es_cargador_original):
        return HttpResponseForbidden(
            "No tienes permiso para reenviar esta factura."
        )

    if factura.estado != Factura.Estado.RECHAZADA:
        messages.error(
            request,
            "Solo se pueden reenviar facturas rechazadas."
        )
        return redirect(
            "detalle_factura",
            factura_id=factura.pk,
        )

    if request.method == "POST":
        formulario = ReenvioFacturaForm(
            request.POST,
            instance=factura,
        )
        archivos = request.FILES.getlist("documentos")
        if formulario.is_valid():
            try:
                reenviar_factura(
                    factura_id=factura.pk,
                    usuario_responsable=request.user,
                    datos_corregidos=formulario.cleaned_data,
                    documentos_nuevos=archivos,
                )
                messages.success(
                    request,
                    "La factura fue corregida y reenviada correctamente "
                    "para un nuevo intento de aprobación."
                )
                return redirect(
                    "detalle_factura",
                    factura_id=factura.pk,
                )
            except (ValidationError, ValueError) as error:
                if hasattr(error, "message_dict"):
                    for campo, errores in error.message_dict.items():
                        for err in errores:
                            messages.error(
                                request,
                                f"{campo}: {err}",
                            )
                elif hasattr(error, "messages"):
                    for err in error.messages:
                        messages.error(request, err)
                else:
                    messages.error(request, str(error))
            except Exception:
                logger.exception(
                    "Error técnico al reenviar la factura %s.",
                    factura.pk,
                )
                messages.error(
                    request,
                    "Ocurrió un error técnico al reenviar la factura. "
                    "Intenta nuevamente."
                )
    else:
        formulario = ReenvioFacturaForm(instance=factura)

    return render(
        request,
        "facturas/reenviar_factura.html",
        {
            "factura": factura,
            "formulario": formulario,
        },
    )