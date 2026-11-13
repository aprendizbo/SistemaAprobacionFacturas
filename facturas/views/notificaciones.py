from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from facturas.models import NotificacionInterna
from facturas.permissions.acceso import (
    usuario_puede_ver_factura,
    usuario_puede_ver_novedad,
)


@login_required
def notificaciones_view(request):
    notificaciones = NotificacionInterna.objects.filter(
        destinatario=request.user
    ).select_related(
        "factura",
        "solicitud",
        "novedad",
    )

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
    notificacion = get_object_or_404(
        NotificacionInterna.objects.select_related(
            "factura",
            "solicitud__factura",
            "novedad__factura",
        ),
        pk=notificacion_id,
        destinatario=request.user,
    )

    # Obtener la factura relacionada, incluso si viene
    # asociada indirectamente mediante una solicitud o novedad.
    factura = None
    if notificacion.novedad_id:
        novedad = notificacion.novedad
        if not usuario_puede_ver_novedad(
            request.user,
            novedad,
        ):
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

    # Validar acceso a la factura, cuando exista.
    if factura:
        if not usuario_puede_ver_factura(
            request.user,
            factura,
        ):
            messages.error(
                request,
                "No tienes permiso para consultar esta factura.",
            )
            return redirect("notificaciones")

    # Marcar la notificación como leída al abrirla
    notificacion.marcar_como_leida()

    if factura:
        return redirect("detalle_factura", factura_id=factura.pk)
    else:
        # En caso de que la notificación no esté asociada a ninguna factura,
        # o sea una notificación general del sistema, se devuelve a la vista
        # de notificaciones informando al respecto
        messages.info(request, "Esta notificación no tiene detalles adicionales.")
        return redirect("notificaciones")