from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from facturas.models import NotificacionInterna
from facturas.permissions.acceso import (
    usuario_puede_ver_factura,
    usuario_puede_ver_novedad,
)


@login_required
def notificaciones_view(request):
    if not request.user.is_active:
        return HttpResponseForbidden("Tu cuenta no está habilitada.")

    notificaciones = NotificacionInterna.objects.filter(
        destinatario=request.user
    ).select_related(
        "factura",
        "solicitud",
        "novedad",
    ).order_by("-fecha_creacion")

    filtro = request.GET.get("filtro", "todas")

    if filtro == "no_leidas":
        notificaciones = notificaciones.filter(leida=False)
    elif filtro == "leidas":
        notificaciones = notificaciones.filter(leida=True)

    total_no_leidas = NotificacionInterna.objects.filter(
        destinatario=request.user,
        leida=False,
    ).count()

    contexto = {
        "notificaciones": notificaciones,
        "total_no_leidas": total_no_leidas,
        "filtro_actual": filtro,
    }

    return render(
        request,
        "facturas/notificaciones.html",
        contexto,
    )


@login_required
@require_POST
def marcar_notificacion_leida(request, notificacion_id):
    if not request.user.is_active:
        return HttpResponseForbidden("Tu cuenta no está habilitada.")

    notificacion = get_object_or_404(
        NotificacionInterna,
        pk=notificacion_id,
        destinatario=request.user,
    )

    notificacion.marcar_como_leida()

    messages.success(
        request,
        "La notificación fue marcada como leída.",
    )

    return redirect("notificaciones")


@login_required
def abrir_notificacion(request, notificacion_id):
    if not request.user.is_active:
        return HttpResponseForbidden("Tu cuenta no está habilitada.")

    notificacion = get_object_or_404(
        NotificacionInterna.objects.select_related(
            "factura",
            "solicitud__factura",
            "novedad__factura",
        ),
        pk=notificacion_id,
        destinatario=request.user,
    )

    factura = None
    if notificacion.novedad_id:
        novedad = notificacion.novedad
        if not usuario_puede_ver_novedad(request.user, novedad):
            messages.error(
                request,
                "No tienes permiso para consultar esta novedad.",
            )
            return redirect("notificaciones")
        factura = novedad.factura

    elif notificacion.solicitud_id:
        factura = notificacion.solicitud.factura

    elif notificacion.factura_id:
        factura = notificacion.factura

    if factura:
        if factura.eliminada_logicamente and not (
            request.user.is_superuser or request.user.perfil == "ADMINISTRADOR"
        ):
            messages.error(
                request,
                "La factura asociada ya no se encuentra disponible.",
            )
            return redirect("notificaciones")

        if not usuario_puede_ver_factura(request.user, factura):
            messages.error(
                request,
                "No tienes permiso para consultar esta factura.",
            )
            return redirect("notificaciones")

    notificacion.marcar_como_leida()

    if factura:
        return redirect("detalle_factura", factura_id=factura.pk)

    messages.info(request, "Esta notificación no tiene detalles adicionales.")
    return redirect("notificaciones")