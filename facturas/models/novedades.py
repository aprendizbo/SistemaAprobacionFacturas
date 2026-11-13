from django.conf import settings
from django.db import models
from .facturas import Factura
from .aprobaciones import SolicitudAprobacion


class NovedadFactura(models.Model):
    
    class Tipo(models.TextChoices):
        FACTURA_SIN_RESPUESTA = 'FACTURA_SIN_RESPUESTA', 'Factura sin respuesta'
        ELIMINACION_LOGICA = 'ELIMINACION_LOGICA', 'Eliminación lógica'
        OTRA = 'OTRA', 'Otra novedad'

    class Estado(models.TextChoices):
        ABIERTA = 'ABIERTA', 'Abierta'
        ATENDIDA = 'ATENDIDA', 'Atendida'
        CERRADA = 'CERRADA', 'Cerrada'

    factura = models.ForeignKey(
        Factura, 
        on_delete=models.PROTECT, 
        related_name='novedades', 
        verbose_name='Factura'
    )
    
    solicitud = models.ForeignKey(
        SolicitudAprobacion, 
        on_delete=models.PROTECT, 
        null=True, 
        blank=True, 
        related_name='novedades', 
        verbose_name='Solicitud relacionada'
    )
    
    tipo = models.CharField(
        max_length=30, 
        choices=Tipo.choices, 
        verbose_name='Tipo de novedad'
    )
    
    estado = models.CharField(
        max_length=15, 
        choices=Estado.choices, 
        default=Estado.ABIERTA, 
        verbose_name='Estado de la novedad'
    )
    
    descripcion = models.TextField(
        verbose_name='Descripción'
    )
    
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.PROTECT, 
        null=True, 
        blank=True, 
        related_name='novedades_creadas', 
        verbose_name='Creada por'
    )
    
    fecha_creacion = models.DateTimeField(
        auto_now_add=True, 
        verbose_name='Fecha de creación'
    )
    
    atendida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.PROTECT, 
        null=True, 
        blank=True, 
        related_name='novedades_atendidas', 
        verbose_name='Atendida por'
    )
    
    fecha_atencion = models.DateTimeField(
        null=True, 
        blank=True, 
        verbose_name='Fecha de atención'
    )
    
    motivo_atencion = models.TextField(
        blank=True, 
        verbose_name='Motivo de atención'
    )

    class Meta:
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['estado', 'fecha_creacion'], name='idx_novedad_estado_fecha'),
            models.Index(fields=['tipo', 'estado'], name='idx_novedad_tipo_estado'),
        ]
        verbose_name = 'Novedad de factura'
        verbose_name_plural = 'Novedades de facturas'

    def __str__(self):
        return f'{self.get_tipo_display()} - {self.factura}'