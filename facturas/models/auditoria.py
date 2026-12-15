from django.conf import settings
from django.db import models
from .facturas import Factura


class RegistroAuditoria(models.Model):

    class Accion(models.TextChoices):
        CREACION = 'CREACION', 'Creación'
        MODIFICACION = 'MODIFICACION', 'Modificación'
        APROBACION = 'APROBACION', 'Aprobación'
        RECHAZO = 'RECHAZO', 'Rechazo'
        DEVOLUCION = 'DEVOLUCION', 'Devolución'
        REENVIO = 'REENVIO', 'Reenvío'
        FINALIZACION = 'FINALIZACION', 'Finalización de factura'
        VENCIMIENTO = 'VENCIMIENTO', 'Vencimiento'
        REACTIVACION = 'REACTIVACION', 'Reactivación'
        ELIMINACION_LOGICA = 'ELIMINACION_LOGICA', 'Eliminación lógica'
        NOTIFICACION = 'NOTIFICACION', 'Notificación'
        CAMBIO_USUARIO = 'CAMBIO_USUARIO', 'Cambio de usuario o perfil'
        GESTION_AREA = 'GESTION_AREA', 'Gestión de área'
        EXPORTACION = 'EXPORTACION', 'Exportación de reporte'
        OTRO = 'OTRO', 'Otra operación'

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='registros_auditoria',
        verbose_name='Usuario responsable'
    )

    factura = models.ForeignKey(
        Factura,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='registros_auditoria',
        verbose_name='Factura relacionada'
    )

    accion = models.CharField(
        max_length=30,
        choices=Accion.choices,
        verbose_name='Acción realizada'
    )

    objeto_tipo = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Tipo de registro afectado'
    )

    objeto_id = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Identificador del registro afectado'
    )

    descripcion = models.TextField(
        verbose_name='Descripción del evento'
    )

    datos = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Datos adicionales'
    )

    fecha_evento = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha del evento'
    )

    class Meta:
        ordering = ['-fecha_evento']
        indexes = [
            models.Index(fields=['fecha_evento'], name='idx_auditoria_fecha'),
            models.Index(fields=['accion', 'fecha_evento'], name='idx_auditoria_accion'),
        ]
        verbose_name = 'Registro de auditoría'
        verbose_name_plural = 'Registros de auditoría'

    def __str__(self):
        return f'{self.accion} - {self.fecha_evento}'