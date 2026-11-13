
from django.urls import path, include
from django.contrib.auth.views import LogoutView

from core.views.autenticacion import (
    login_view,
    dashboard,
    usuarios_view,
)

urlpatterns = [
    path("", login_view, name="login"),
    path("dashboard/", dashboard, name="dashboard"),
    path("usuarios/", usuarios_view, name="usuarios"),
    path("facturas/", include("facturas.urls")),
    path(
        "logout/",
        LogoutView.as_view(next_page="login"),
        name="logout",
    ),
]
