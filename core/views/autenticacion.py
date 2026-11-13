from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect

from core.forms import UsuarioCrearForm
from core.models import Usuario
from core.permisos import perfiles_permitidos


def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        usuario = authenticate(
            request,
            username=username,
            password=password
        )

        if usuario is not None:
            login(request, usuario)
            return redirect("dashboard")

        messages.error(
            request,
            "Usuario o contraseña incorrectos."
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

    if request.method == "POST":
        form = UsuarioCrearForm(request.POST)

        if form.is_valid():
            usuario = form.save()

            messages.success(
                request,
                f"El usuario {usuario.username} fue creado correctamente."
            )

            return redirect("usuarios")

        messages.error(
            request,
            "No se pudo crear el usuario. Revisa los datos ingresados."
        )

    else:
        form = UsuarioCrearForm()

    usuarios = Usuario.objects.all().order_by("username")

    contexto = {
        "form": form,
        "usuarios": usuarios,
    }

    return render(
        request,
        "core/usuarios.html",
        contexto
    )