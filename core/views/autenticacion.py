import logging

from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from core.forms import UsuarioCrearForm
from core.models import Area, Usuario
from core.permisos import perfiles_permitidos
from facturas.models import RegistroAuditoria
from facturas.services.auditoria import (
    obtener_ip_cliente,
    registrar_auditoria,
)

logger = logging.getLogger(__name__)

DOMINIO_CORPORATIVO = "@boccherini.com.co"
MAX_INTENTOS_LOGIN = 5
TIEMPO_BLOQUEO_SEGUNDOS = 900  # 15 minutos


def _claves_login(request, username):
    ip = obtener_ip_cliente(request) or "desconocida"
    usuario_norm = (username or "").strip().lower()
    return (
        f"login_fail_user:{ip}:{usuario_norm}",
        f"login_fail_ip:{ip}",
        ip,
    )


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        clave_user, clave_ip, ip = _claves_login(request, username)
        intentos_user = cache.get(clave_user, 0)
        intentos_ip = cache.get(clave_ip, 0)

        if intentos_user >= MAX_INTENTOS_LOGIN or intentos_ip >= (MAX_INTENTOS_LOGIN * 3):
            logger.warning(
                "Acceso bloqueado temporalmente por intentos fallidos | usuario=%s | ip=%s",
                username,
                ip,
            )
            messages.error(
                request,
                "Demasiados intentos fallidos. Por seguridad, espera 15 minutos antes de volver a intentar.",
            )
            return render(request, "core/login.html")

        usuario = authenticate(
            request,
            username=username,
            password=password,
        )

        if usuario is not None and usuario.is_active:
            cache.delete(clave_user)
            login(request, usuario)

            registrar_auditoria(
                usuario=usuario,
                accion=RegistroAuditoria.Accion.OTRO,
                descripcion=f"Inicio de sesión exitoso de {usuario.username}.",
                objeto=usuario,
                datos={"evento": "LOGIN_EXITOSO"},
                request=request,
            )

            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)

            return redirect("dashboard")

        nuevos_intentos_user = intentos_user + 1
        cache.set(clave_user, nuevos_intentos_user, TIEMPO_BLOQUEO_SEGUNDOS)
        cache.set(clave_ip, intentos_ip + 1, TIEMPO_BLOQUEO_SEGUNDOS)

        logger.warning(
            "Intento de inicio de sesión fallido (%s/%s) | usuario=%s | ip=%s",
            nuevos_intentos_user,
            MAX_INTENTOS_LOGIN,
            username,
            ip,
        )

        registrar_auditoria(
            usuario=None,
            accion=RegistroAuditoria.Accion.OTRO,
            descripcion=f"Intento fallido de inicio de sesión para el usuario '{username}'.",
            datos={
                "evento": "LOGIN_FALLIDO",
                "username_intentado": username,
                "intento_numero": nuevos_intentos_user,
            },
            request=request,
        )

        restantes = max(MAX_INTENTOS_LOGIN - nuevos_intentos_user, 0)
        if restantes == 0:
            messages.error(
                request,
                "Has superado el límite de intentos. El acceso quedó bloqueado temporalmente por 15 minutos.",
            )
        else:
            messages.error(
                request,
                f"Usuario o contraseña incorrectos. Intentos restantes antes del bloqueo temporal: {restantes}.",
            )

    return render(request, "core/login.html")


@login_required
def dashboard(request):
    from facturas.models import NotificacionInterna

    total_no_leidas = NotificacionInterna.objects.filter(
        destinatario=request.user,
        leida=False,
    ).count()
    contexto = {
        "total_no_leidas": total_no_leidas,
    }
    return render(
        request,
        "core/dashboard.html",
        contexto,
    )


@login_required
@perfiles_permitidos()
def usuarios_view(request):
    areas_activas = Area.objects.filter(activa=True).order_by("nombre")
    area_seleccionada_form = ""

    if request.method == "POST":
        accion = request.POST.get("accion", "crear")

        if accion == "asignar_area":
            usuario_id = request.POST.get("usuario_id")
            area_id = request.POST.get("area_id") or None
            usuario_obj = get_object_or_404(Usuario, pk=usuario_id)
            area_anterior = str(usuario_obj.area) if usuario_obj.area else "Sin área"

            if area_id:
                area_nueva = get_object_or_404(Area, pk=area_id)
                usuario_obj.area = area_nueva
            else:
                usuario_obj.area = None

            usuario_obj.save(update_fields=["area"])
            area_nueva_txt = str(usuario_obj.area) if usuario_obj.area else "Sin área"

            registrar_auditoria(
                usuario=request.user,
                accion=RegistroAuditoria.Accion.CAMBIO_USUARIO,
                descripcion=f"Cambio de área para usuario {usuario_obj.username}: {area_anterior} -> {area_nueva_txt}",
                objeto=usuario_obj,
                datos={"area_anterior": area_anterior, "area_nueva": area_nueva_txt},
                request=request,
            )
            messages.success(
                request,
                f"Área actualizada para {usuario_obj.username} ({area_nueva_txt}).",
            )
            return redirect("usuarios")

        if accion == "toggle_activo":
            usuario_id = request.POST.get("usuario_id")
            usuario_obj = get_object_or_404(Usuario, pk=usuario_id)

            if usuario_obj.pk == request.user.pk:
                messages.error(
                    request,
                    "No puedes desactivar tu propia cuenta mientras tienes sesión activa.",
                )
                return redirect("usuarios")

            usuario_obj.is_active = not usuario_obj.is_active
            usuario_obj.save(update_fields=["is_active"])
            estado_txt = "activado" if usuario_obj.is_active else "desactivado"

            registrar_auditoria(
                usuario=request.user,
                accion=RegistroAuditoria.Accion.CAMBIO_USUARIO,
                descripcion=f"Usuario {usuario_obj.username} {estado_txt} por {request.user.username}.",
                objeto=usuario_obj,
                datos={"is_active": usuario_obj.is_active},
                request=request,
            )
            messages.success(
                request,
                f"El usuario {usuario_obj.username} fue {estado_txt} correctamente.",
            )
            return redirect("usuarios")

        form = UsuarioCrearForm(request.POST)
        area_seleccionada_form = request.POST.get("area", "")
        correo = request.POST.get("email", "").strip().lower()

        if form.is_valid():
            usuario = form.save(commit=False)
            area_id = area_seleccionada_form or None

            if (
                not correo
                or not correo.endswith(DOMINIO_CORPORATIVO)
                or len(correo) <= len(DOMINIO_CORPORATIVO)
            ):
                messages.error(
                    request,
                    f"El correo electrónico es obligatorio y debe ser corporativo ({DOMINIO_CORPORATIVO}).",
                )
            elif Usuario.objects.filter(email__iexact=correo).exists():
                messages.error(
                    request,
                    "Ya existe un usuario registrado con ese correo corporativo.",
                )
            elif usuario.perfil == Usuario.Perfil.APROBADOR and not area_id:
                messages.error(
                    request,
                    "Los usuarios con perfil Aprobador deben tener un área asignada.",
                )
            else:
                usuario.email = correo
                if area_id:
                    usuario.area = get_object_or_404(Area, pk=area_id)
                usuario.save()

                registrar_auditoria(
                    usuario=request.user,
                    accion=RegistroAuditoria.Accion.CAMBIO_USUARIO,
                    descripcion=f"Creación de usuario {usuario.username} ({usuario.get_perfil_display()})",
                    objeto=usuario,
                    datos={
                        "perfil": usuario.perfil,
                        "email": usuario.email,
                        "area": str(usuario.area) if usuario.area else None,
                    },
                    request=request,
                )
                messages.success(
                    request,
                    f"El usuario {usuario.username} fue creado correctamente.",
                )
                return redirect("usuarios")
        else:
            for campo, errores in form.errors.items():
                etiqueta = form.fields[campo].label if campo in form.fields else "Formulario"
                for err in errores:
                    messages.error(request, f"{etiqueta}: {err}")
    else:
        form = UsuarioCrearForm()

    usuarios = Usuario.objects.select_related("area").all().order_by("username")

    contexto = {
        "form": form,
        "usuarios": usuarios,
        "areas": areas_activas,
        "area_seleccionada_form": area_seleccionada_form,
    }

    return render(
        request,
        "core/usuarios.html",
        contexto,
    )