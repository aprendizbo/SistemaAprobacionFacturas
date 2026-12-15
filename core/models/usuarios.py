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
    area = models.ForeignKey(
        'core.Area',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='usuarios',
        verbose_name='Área asignada',
        help_text='Área a la que pertenece el usuario (obligatorio para aprobadores).'
    )

    def __str__(self):
        return self.get_full_name() or self.username