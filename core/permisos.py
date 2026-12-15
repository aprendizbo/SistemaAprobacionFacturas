from functools import wraps

from django.core.exceptions import PermissionDenied


def perfiles_permitidos(*perfiles):
    def decorador(vista):
        @wraps(vista)
        def wrapper(request, *args, **kwargs):
            usuario = request.user

            if not usuario.is_authenticated or not usuario.is_active:
                raise PermissionDenied

            if (
                not usuario.is_superuser
                and usuario.perfil != "ADMINISTRADOR"
                and usuario.perfil not in perfiles
            ):
                raise PermissionDenied

            return vista(request, *args, **kwargs)

        return wrapper

    return decorador