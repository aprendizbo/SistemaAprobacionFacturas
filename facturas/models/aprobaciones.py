from django.conf import settings
from django.db import models
from .facturas import Factura


class SolicitudAprobacion(models.Model):
    
    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        APROBADA = 'APROBADA', 'Aprobada'
        RECHAZADA = 'RECHAZADA', 'Rechazada'
        VENCIDA = 'VENCIDA', 'Vencida'

    factura = models.ForeignKey(
        Factura, 
        on_delete=models.PROTECT, 
        related_name='solicitudes_aprobacion', 
        verbose_name='Factura'
    )
    
    numero_intento = models.PositiveIntegerField(
        verbose_name='Número de intento'
    )
    
    estado = models.CharField(
        max_length=20, 
        choices=Estado.choices, 
        default=Estado.PENDIENTE, 
        verbose_name='Estado de aprobación'
    )
    
    fecha_asignacion = models.DateTimeField(
        verbose_name='Fecha de asignación'
    )
    
    fecha_limite = models.DateTimeField(
        verbose_name='Fecha límite'
    )
    
    fecha_decision = models.DateTimeField(
        null=True, 
        blank=True, 
        verbose_name='Fecha de decisión'
    )
    
    decidido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.PROTECT, 
        null=True, 
        blank=True, 
        related_name='decisiones_aprobacion', 
        verbose_name='Decidido por'
    )
    
    comentario = models.TextField(
        blank=True, 
        verbose_name='Comentario de la decisión'
    )

    class Meta:
        ordering = ['-numero_intento']
        constraints = [
            models.UniqueConstraint(fields=['factura', 'numero_intento'], name='unique_intento_por_factura'),
            models.UniqueConstraint(fields=['factura'], condition=models.Q(estado='PENDIENTE'), name='unique_solicitud_pendiente_factura')
        ]
        verbose_name = 'Solicitud de aprobación'
        verbose_name_plural = 'Solicitudes de aprobación'

    def __str__(self):
        return f'{self.factura.numero_factura} Intento {self.numero_intento}'


class AsignacionAprobador(models.Model):
    
    solicitud = models.ForeignKey(
        SolicitudAprobacion, 
        on_delete=models.PROTECT, 
        related_name='aprobadores_asignados', 
        verbose_name='Solicitud'
    )
    
    aprobador = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.PROTECT, 
        related_name='asignaciones_aprobacion', 
        verbose_name='Aprobador'
    )
    
    fecha_notificacion = models.DateTimeField(
        null=True, 
        blank=True, 
        verbose_name='Fecha de notificación'
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['solicitud', 'aprobador'], name='unique_aprobador_por_solicitud')
        ]
        verbose_name = 'Asignación de aprobador'
        verbose_name_plural = 'Asignaciones de aprobadores'

    def __str__(self):
        return f'{self.aprobador} {self.solicitud}'


class DocumentoRespuesta(models.Model):
    
    solicitud = models.ForeignKey(
        SolicitudAprobacion,
        on_delete=models.PROTECT,
        related_name='documentos_respuesta',
        verbose_name='Solicitud de aprobación'
    )
    
    cargado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='documentos_respuesta_cargados',
        verbose_name='Cargado por'
    )
    
    archivo = models.FileField(
        upload_to='facturas/respuestas/%Y/%m/',
        verbose_name='Documento de respuesta'
    )
    
    nombre_original = models.CharField(
        max_length=255,
        verbose_name='Nombre original'
    )
    
    fecha_carga = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de carga'
    )
    
    class Meta:
        ordering = ['fecha_carga']
        verbose_name = 'Documento de respuesta'
        verbose_name_plural = 'Documentos de respuesta'
        
    def __str__(self):
        return f'Respuesta de aprobación #{self.solicitud.numero_intento} - {self.nombre_original}'