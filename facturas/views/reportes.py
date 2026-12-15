from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import render

from core.models import Area, Usuario
from facturas.models import Factura, RegistroAuditoria
from facturas.services.auditoria import registrar_auditoria
from facturas.services.reportes_excel import (
    filtrar_facturas_reporte,
    generar_excel_facturas,
)


def _puede_ver_todas_las_areas(usuario):
    return usuario.is_superuser or usuario.perfil in (
        Usuario.Perfil.ADMINISTRADOR,
        Usuario.Perfil.CARGADOR,
        Usuario.Perfil.SEGUIMIENTO,
    )


@login_required
def reportes_excel_view(request):
    puede_global = _puede_ver_todas_las_areas(request.user)

    area_id = request.GET.get("area", "TODAS")
    periodo = request.GET.get("periodo", "MES")
    estado = request.GET.get("estado", "TODAS")
    fecha_inicio = request.GET.get("fecha_inicio") or None
    fecha_fin = request.GET.get("fecha_fin") or None

    if not puede_global:
        if not request.user.area:
            raise PermissionDenied("No tienes un área asignada para consultar reportes.")
        area_id = str(request.user.area.id)
        areas = Area.objects.filter(pk=request.user.area.id)
    else:
        areas = Area.objects.filter(activa=True).order_by("nombre")

    facturas_qs = filtrar_facturas_reporte(
        area_id=area_id,
        periodo=periodo,
        estado=estado,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )

    total_valor = facturas_qs.aggregate(total=Sum("valor"))["total"] or 0
    total_aprobadas = facturas_qs.filter(estado=Factura.Estado.APROBADA).count()
    total_rechazadas = facturas_qs.filter(estado=Factura.Estado.RECHAZADA).count()
    total_pendientes = facturas_qs.filter(estado=Factura.Estado.PENDIENTE).count()

    context = {
        "areas": areas,
        "puede_global": puede_global,
        "area_seleccionada": str(area_id),
        "periodo_seleccionado": periodo,
        "estado_seleccionado": estado,
        "fecha_inicio": fecha_inicio or "",
        "fecha_fin": fecha_fin or "",
        "facturas": facturas_qs[:50],
        "total_facturas": facturas_qs.count(),
        "total_valor": total_valor,
        "total_aprobadas": total_aprobadas,
        "total_rechazadas": total_rechazadas,
        "total_pendientes": total_pendientes,
    }
    return render(request, "facturas/reportes.html", context)


@login_required
def descargar_excel_view(request):
    puede_global = _puede_ver_todas_las_areas(request.user)

    area_id = request.GET.get("area", "TODAS")
    periodo = request.GET.get("periodo", "MES")
    estado = request.GET.get("estado", "TODAS")
    fecha_inicio = request.GET.get("fecha_inicio") or None
    fecha_fin = request.GET.get("fecha_fin") or None

    if not puede_global:
        if not request.user.area:
            raise PermissionDenied("No tienes un área asignada para descargar reportes.")
        area_id = str(request.user.area.id)

    wb, nombre_archivo = generar_excel_facturas(
        area_id=area_id,
        periodo=periodo,
        estado=estado,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )

    registrar_auditoria(
        usuario=request.user,
        accion=RegistroAuditoria.Accion.EXPORTACION,
        descripcion=f"Descarga de reporte Excel: {nombre_archivo}",
        objeto=request.user,
        datos={
            "archivo": nombre_archivo,
            "area_id": area_id,
            "periodo": periodo,
            "estado": estado,
            "fecha_inicio": fecha_inicio,
            "fecha_fin": fecha_fin,
        },
        request=request,
    )

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{nombre_archivo}"'
    wb.save(response)
    return response