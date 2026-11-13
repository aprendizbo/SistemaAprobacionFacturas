from django.conf import settings
from django.db import models
from .facturas import Factura
from .aprobaciones import SolicitudAprobacion
from django.utils import timezone

class NotificacionCorreo(models.Model):
    
    class Tipo(models.TextChoices):
        NUEVA_FACTURA = 'NUEVA_FACTURA', 'Nueva factura'
        APROBACION_PENDIENTE = 'APROBACION_PENDIENTE', 'Solicitud de aprobación'
        VENCIMIENTO_PROXIMO = 'VENCIMIENTO_PROXIMO', 'Vencimiento próximo'
        FACTURA_VENCIDA = 'FACTURA_VENCIDA', 'Factura vencida'
        FACTURA_APROBADA = 'FACTURA_APROBADA', 'Factura aprobada'
        FACTURA_RECHAZADA = 'FACTURA_RECHAZADA', 'Factura rechazada'
        FACTURA_REACTIVADA = 'FACTURA_REACTIVADA', 'Factura reactivada'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        EN_PROCESO = 'EN_PROCESO', 'En proceso'
        ENVIADO = 'ENVIADO', 'Enviado'
        FALLIDO = 'FALLIDO', 'Fallido'

    factura = models.ForeignKey(
        Factura, 
        on_delete=models.PROTECT, 
        null=True, 
        blank=True, 
        related_name='notificaciones', 
        verbose_name='Factura'
    )
    
    solicitud = models.ForeignKey(
        SolicitudAprobacion, 
        on_delete=models.PROTECT, 
        null=True, 
        blank=True, 
        related_name='notificaciones', 
        verbose_name='Solicitud relacionada'
    )
    
    destinatario = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='notificaciones_recibidas', 
        verbose_name='Usuario destinatario'
    )
    
    correo_destino = models.EmailField(
        max_length=254, 
        verbose_name='Correo destinatario'
    )
    
    tipo = models.CharField(
        max_length=30, 
        choices=Tipo.choices, 
        verbose_name='Tipo de notificación'
    )
    
    asunto = models.CharField(
        max_length=255, 
        verbose_name='Asunto'
    )
    
    estado = models.CharField(
        max_length=15, 
        choices=Estado.choices, 
        default=Estado.PENDIENTE, 
        verbose_name='Estado del envío'
    )
    
    fecha_creacion = models.DateTimeField(
        auto_now_add=True, 
        verbose_name='Fecha de creación'
    )

    fecha_programada = models.DateTimeField(
        default=timezone.now,
        verbose_name='Fecha programada para envío'
    )
    
    intentos_envio = models.PositiveSmallIntegerField(
        default=0,
        verbose_name='Número de intentos de envío'
    )
    
    fecha_ultimo_intento = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Fecha del último intento'
    )
    
    fecha_envio = models.DateTimeField(
        null=True, 
        blank=True, 
        verbose_name='Fecha de envío'
    )
    
    mensaje_error = models.TextField(
        blank=True, 
        verbose_name='Detalle del error'
    )

    class Meta:
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['estado', 'fecha_creacion'], name='idx_correo_estado_fecha'),
            models.Index(fields=['tipo', 'fecha_creacion'], name='idx_correo_tipo_fecha'),
            models.Index(fields=['estado', 'fecha_programada'], name='idx_correo_estado_prog'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["destinatario", "solicitud", "tipo"],
                condition=models.Q(solicitud__isnull=False),
                name="uq_correo_dest_sol_tipo",
            ),
        ]
        verbose_name = 'Notificación por correo'
        verbose_name_plural = 'Notificaciones por correo'

    def __str__(self):
        return f'{self.tipo} - {self.correo_destino}'


class NotificacionInterna(models.Model):
    
    class Tipo(models.TextChoices):
        NUEVA_FACTURA = 'NUEVA_FACTURA', 'Nueva factura pendiente'
        RECORDATORIO_1 = 'RECORDATORIO_1', 'Primer recordatorio'
        RECORDATORIO_2 = 'RECORDATORIO_2', 'Segundo recordatorio'
        RECORDATORIO_FINAL = 'RECORDATORIO_FINAL', 'Recordatorio final'
        FACTURA_SIN_RESPUESTA = 'FACTURA_SIN_RESPUESTA', 'Factura sin respuesta'
        FACTURA_APROBADA = 'FACTURA_APROBADA', 'Factura aprobada'
        FACTURA_RECHAZADA = 'FACTURA_RECHAZADA', 'Factura rechazada'
        FACTURA_REACTIVADA = 'FACTURA_REACTIVADA', 'Factura reactivada'
        SISTEMA = 'SISTEMA', 'Notificación del sistema'
        
    destinatario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='notificaciones_internas',
        verbose_name='Usuario destinatario'
    )
    
    factura = models.ForeignKey(
        Factura,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='notificaciones_internas',
        verbose_name='Factura relacionada'
    )
    
    solicitud = models.ForeignKey(
        SolicitudAprobacion,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='notificaciones_internas',
        verbose_name='Solicitud relacionada'
    )
    
    novedad = models.ForeignKey(
        'facturas.NovedadFactura',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='notificaciones_internas',
        verbose_name='Novedad relacionada'
    )
    
    tipo = models.CharField(
        max_length=30,
        choices=Tipo.choices,
        verbose_name='Tipo de notificación'
    )
    
    titulo = models.CharField(
        max_length=180,
        default='Notificación del sistema',
        verbose_name='Título de la notificación'
    )
    
    mensaje = models.TextField(
        verbose_name='Mensaje de la notificación'
    )
    
    datos = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Información adicional'
    )
    
    leida = models.BooleanField(
        default=False,
        verbose_name='¿Leída?'
    )
    
    fecha_creacion = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de creación'
    )
    
    fecha_lectura = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Fecha de lectura'
    )

    class Meta:
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['destinatario', 'leida', '-fecha_creacion'], name='idx_notif_int_dest_leida'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["destinatario", "solicitud", "tipo"],
                condition=models.Q(solicitud__isnull=False),
                name="uq_notif_dest_sol_tipo",
            ),
        ]
        verbose_name = 'Notificación interna'
        verbose_name_plural = 'Notificaciones internas'

    def __str__(self):
        return f'{self.get_tipo_display()} - {self.destinatario}'

    def marcar_como_leida(self):
        from django.utils import timezone
        if not self.leida:
            self.leida = True
            self.fecha_lectura = timezone.now()
            self.save(update_fields=['leida', 'fecha_lectura'])