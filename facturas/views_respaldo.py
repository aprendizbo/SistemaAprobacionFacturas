import logging
from django.utils.dateparse import parse_date
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import HttpResponseForbidden

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from facturas.forms import FacturaForm, validar_documentos
from facturas.models import (
    AsignacionAprobador,
    DocumentoFactura,
    Factura,
    NotificacionInterna,
    RegistroAuditoria,
    SolicitudAprobacion,
)
from facturas.permissions.acceso import (
    usuario_puede_ver_factura,
    usuario_puede_ver_novedad,
    facturas_visibles_para_usuario,
)
from facturas.services.aprobaciones import (
    crear_solicitud_aprobacion,
    decidir_solicitud_aprobacion,
)


logger = logging.getLogger(__name__)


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

    # Validar que el usuario tenga permisos sobre la factura
    if not usuario_puede_ver_factura(request.user, factura):
        messages.error(
            request,
            "No tienes permiso para consultar el detalle de esta factura."
        )
        return redirect("dashboard")

    # Cargar los registros de auditoría asociados a la factura
    auditoria = RegistroAuditoria.objects.filter(
        factura=factura
    ).select_related(
        "usuario"
    ).order_by("-fecha_evento")

    contexto = {
        "factura": factura,
        "auditoria": auditoria,
    }

    return render(
        request,
        "facturas/detalle.html",
        contexto,
    )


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
                for archivo in archivos:
                    documento = DocumentoFactura(
                        factura=factura,
                        nombre_original=archivo.name,
                    )
                    documento.archivo.save(
                        archivo.name,
                        archivo,
                        save=True,
                    )
                    archivos_guardados.append(
                        documento.archivo.name
                    )
                crear_solicitud_aprobacion(
                    factura,
                    usuario_responsable=request.user,
                )
            messages.success(
                request,
                "La factura fue cargada y enviada correctamente a aprobación.",
            )
            return redirect(
                "detalle_factura",
                factura_id=factura.pk,
            )
        except ValidationError as error:
            for nombre in archivos_guardados:
                default_storage.delete(nombre)
            
            # Completado el bloque truncado:
            if hasattr(error, "message_dict"):
                for campo, errores in error.message_dict.items():
                    for err in errores:
                        messages.error(request, f"{campo}: {err}")
            elif hasattr(error, "messages"):
                for err in error.messages:
                    messages.error(request, err)
            else:
                messages.error(request, str(error))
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

    facturas = facturas_visibles_para_usuario(request.user)

    # Excluir eliminaciones lógicas del listado ordinario.
    facturas = facturas.filter(
        eliminada_logicamente=False
    )

    # Búsqueda por número de factura o proveedor.
    busqueda = request.GET.get("buscar", "").strip()
    if busqueda:
        facturas = facturas.filter(
            Q(numero_factura__icontains=busqueda)
            | Q(proveedor__icontains=busqueda)
        )

    # Filtro por estado.
    estado = request.GET.get("estado", "").strip()
    estados_validos = [
        opcion[0] for opcion in Factura.Estado.choices
        if opcion[0] != Factura.Estado.ELIMINADA
    ]
    if estado in estados_validos:
        facturas = facturas.filter(estado=estado)

    # Filtros por fechas de creación ajustados.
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

    contexto = {
        "facturas": facturas,
        "busqueda": busqueda,
        "estado": estado,
        "desde": desde_texto,  # Se envía el texto original al template para rellenar los inputs
        "hasta": hasta_texto,
        "estados_validos": Factura.Estado.choices,
    }

    return render(request, "facturas/listado_facturas.html", contexto)