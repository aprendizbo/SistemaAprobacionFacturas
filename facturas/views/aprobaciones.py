import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from facturas.models import (
    AsignacionAprobador,
    NotificacionInterna,
    SolicitudAprobacion,
)
from facturas.services.aprobaciones import decidir_solicitud_aprobacion


logger = logging.getLogger(__name__)


@login_required
def bandeja_aprobador_view(request):
    if not request.user.is_active or request.user.perfil != "APROBADOR":
        return HttpResponseForbidden(
            "Esta sección es exclusiva para usuarios con perfil Aprobador."
        )

    estado_filtro = request.GET.get("estado", "TODAS").strip().upper()
    busqueda = request.GET.get("buscar", "").strip()

    solicitudes_base = SolicitudAprobacion.objects.filter(
        aprobadores_asignados__aprobador=request.user,
        factura__eliminada_logicamente=False,
    ).select_related(
        "factura",
        "factura__area",
        "factura__cargada_por",
        "decidido_por",
    ).distinct()

    if request.user.area_id:
        solicitudes_base = solicitudes_base.filter(
            factura__area_id=request.user.area_id
        )

    total_todas = solicitudes_base.count()
    total_pendientes = solicitudes_base.filter(
        estado=SolicitudAprobacion.Estado.PENDIENTE
    ).count()
    total_aprobadas = solicitudes_base.filter(
        estado=SolicitudAprobacion.Estado.APROBADA
    ).count()
    total_rechazadas = solicitudes_base.filter(
        estado=SolicitudAprobacion.Estado.RECHAZADA
    ).count()

    solicitudes = solicitudes_base

    if estado_filtro in ("PENDIENTE", "APROBADA", "RECHAZADA"):
        solicitudes = solicitudes.filter(estado=estado_filtro)
    else:
        estado_filtro = "TODAS"

    if busqueda:
        solicitudes = solicitudes.filter(
            Q(factura__numero_factura__icontains=busqueda)
            | Q(factura__proveedor__icontains=busqueda)
        )

    solicitudes = solicitudes.order_by("-fecha_asignacion")

    total_no_leidas = NotificacionInterna.objects.filter(
        destinatario=request.user,
        leida=False,
    ).count()

    contexto = {
        "solicitudes": solicitudes,
        "estado_filtro": estado_filtro,
        "busqueda": busqueda,
        "total_todas": total_todas,
        "total_pendientes": total_pendientes,
        "total_aprobadas": total_aprobadas,
        "total_rechazadas": total_rechazadas,
        "total_no_leidas": total_no_leidas,
        "ahora": timezone.now(),
    }

    return render(request, "facturas/bandeja_aprobador.html", contexto)


@login_required
def revisar_solicitud_view(request, solicitud_id):
    if not request.user.is_active or request.user.perfil != "APROBADOR":
        return HttpResponseForbidden(
            "No tienes permisos para aprobar o rechazar facturas."
        )

    solicitud = get_object_or_404(
        SolicitudAprobacion.objects.select_related(
            "factura",
            "factura__area",
            "factura__cargada_por",
            "decidido_por",
        ).prefetch_related(
            "factura__documentos",
        ),
        pk=solicitud_id,
        factura__eliminada_logicamente=False,
    )

    asignado = AsignacionAprobador.objects.filter(
        solicitud=solicitud,
        aprobador=request.user,
    ).exists()

    if not asignado:
        return HttpResponseForbidden(
            "No estás asignado a esta solicitud de aprobación."
        )

    if (
        request.user.area_id
        and solicitud.factura.area_id
        and solicitud.factura.area_id != request.user.area_id
    ):
        return HttpResponseForbidden(
            "Esta factura no corresponde a tu área asignada."
        )

    if request.method == "POST":
        decision = request.POST.get("decision", "").strip().upper()
        comentario = request.POST.get("comentario", "").strip()

        try:
            decidir_solicitud_aprobacion(
                solicitud_id=solicitud.pk,
                aprobador=request.user,
                decision=decision,
                comentario=comentario,
            )
            accion_txt = "aprobada" if decision == "APROBADA" else "rechazada"
            messages.success(
                request,
                f"La factura {solicitud.factura.numero_factura} fue {accion_txt} correctamente.",
            )
            return redirect("bandeja_aprobador")

        except ValidationError as error:
            if hasattr(error, "messages"):
                for err in error.messages:
                    messages.error(request, err)
            else:
                messages.error(request, str(error))
        except Exception:
            logger.exception(
                "Error técnico al registrar decisión de solicitud %s",
                solicitud.pk,
            )
            messages.error(
                request,
                "Ocurrió un error técnico al registrar la decisión. Intenta nuevamente.",
            )

    plazo_vencido = timezone.now() > solicitud.fecha_limite
    puede_decidir = (
        solicitud.estado == SolicitudAprobacion.Estado.PENDIENTE
        and not plazo_vencido
    )

    contexto = {
        "solicitud": solicitud,
        "factura": solicitud.factura,
        "documentos": solicitud.factura.documentos.all(),
        "puede_decidir": puede_decidir,
        "plazo_vencido": plazo_vencido,
    }

    return render(request, "facturas/revisar_solicitud.html", contexto)