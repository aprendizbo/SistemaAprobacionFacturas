from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render

from core.models import Area, Usuario
from facturas.models import RegistroAuditoria
from facturas.services.auditoria import registrar_auditoria


def _es_admin(usuario):
    return usuario.is_superuser or usuario.perfil == Usuario.Perfil.ADMINISTRADOR


@login_required
def areas_view(request):
    if not _es_admin(request.user):
        raise PermissionDenied("Solo el administrador puede gestionar las áreas.")

    if request.method == "POST":
        accion = request.POST.get("accion")

        if accion == "crear":
            nombre = request.POST.get("nombre", "").strip()
            sigla = request.POST.get("sigla", "").strip().upper()
            centro_costo = request.POST.get("centro_costo", "").strip()

            if not nombre or not sigla:
                messages.error(request, "El nombre y la sigla del área son obligatorios.")
                return redirect("areas")

            try:
                area = Area.objects.create(
                    nombre=nombre,
                    sigla=sigla,
                    centro_costo=centro_costo or None,
                    activa=True,
                )
                registrar_auditoria(
                    usuario=request.user,
                    accion=RegistroAuditoria.Accion.GESTION_AREA,
                    descripcion=f"Creación de área {area.nombre} ({area.sigla})",
                    objeto=area,
                    datos={"sigla": area.sigla, "centro_costo": area.centro_costo},
                    request=request,
                )
                messages.success(request, f"Área '{area.nombre} ({area.sigla})' creada correctamente.")
            except IntegrityError:
                messages.error(request, "Ya existe un área con ese nombre o esa sigla.")

        elif accion == "editar":
            area_id = request.POST.get("area_id")
            area = get_object_or_404(Area, pk=area_id)
            nombre_anterior = area.nombre
            sigla_anterior = area.sigla

            nombre = request.POST.get("nombre", "").strip()
            sigla = request.POST.get("sigla", "").strip().upper()
            centro_costo = request.POST.get("centro_costo", "").strip()

            if not nombre or not sigla:
                messages.error(request, "El nombre y la sigla del área son obligatorios.")
                return redirect("areas")

            try:
                area.nombre = nombre
                area.sigla = sigla
                area.centro_costo = centro_costo or None
                area.save()
                registrar_auditoria(
                    usuario=request.user,
                    accion=RegistroAuditoria.Accion.GESTION_AREA,
                    descripcion=f"Edición de área {area.nombre} ({area.sigla})",
                    objeto=area,
                    datos={
                        "antes": {"nombre": nombre_anterior, "sigla": sigla_anterior},
                        "despues": {"nombre": area.nombre, "sigla": area.sigla},
                    },
                    request=request,
                )
                messages.success(request, f"Área '{area.nombre}' actualizada correctamente.")
            except IntegrityError:
                messages.error(request, "Ya existe otra área con ese nombre o esa sigla.")

        elif accion == "toggle_estado":
            area_id = request.POST.get("area_id")
            area = get_object_or_404(Area, pk=area_id)
            area.activa = not area.activa
            area.save(update_fields=["activa"])
            estado_txt = "activada" if area.activa else "desactivada"
            registrar_auditoria(
                usuario=request.user,
                accion=RegistroAuditoria.Accion.GESTION_AREA,
                descripcion=f"Área {area.nombre} ({area.sigla}) {estado_txt}",
                objeto=area,
                datos={"activa": area.activa},
                request=request,
            )
            messages.success(request, f"Área '{area.nombre}' {estado_txt}.")

        return redirect("areas")

    areas = Area.objects.all().order_by("-activa", "nombre")
    return render(request, "core/areas.html", {"areas": areas})