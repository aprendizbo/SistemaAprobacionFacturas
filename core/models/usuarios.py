from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):

    class Perfil(models.TextChoices):
        ADMINISTRADOR = 'ADMINISTRADOR', 'Administrador'
        CARGADOR = 'CARGADOR', 'Cargador de facturas'
        APROBADOR = 'APROBADOR', 'Aprobador'
        SEGUIMIENTO = 'SEGUIMIENTO', 'Responsable de seguimiento'

    perfil = models.CharField(
        max_length=20,
        choices=Perfil.choices,
        default=Perfil.CARGADOR,
        verbose_name='Perfil de usuario'
    )

    def __str__(self):
        return self.get_full_name() or self.username