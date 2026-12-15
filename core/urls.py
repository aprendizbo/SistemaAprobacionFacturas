from django.urls import path, include
from django.contrib.auth.views import LogoutView

from core.views.autenticacion import (
    login_view,
    dashboard,
    usuarios_view,
)
from core.views.areas import areas_view

urlpatterns = [
    path("", login_view, name="login"),
    path("dashboard/", dashboard, name="dashboard"),
    path("usuarios/", usuarios_view, name="usuarios"),
    path("areas/", areas_view, name="areas"),
    path("facturas/", include("facturas.urls")),
    path(
        "logout/",
        LogoutView.as_view(next_page="login"),
        name="logout",
    ),
]