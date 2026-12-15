from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class Factura(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente de aprobación'
        APROBADA = 'APROBADA', 'Aprobada'
        RECHAZADA = 'RECHAZADA', 'Rechazada'
        FINALIZADA = 'FINALIZADA', 'Finalizada'
        VENCIDA = 'VENCIDA', 'Vencida'
        ELIMINADA = 'ELIMINADA', 'Eliminada lógicamente'

    numero_factura = models.CharField(
        max_length=100,
        verbose_name='Número de factura'
    )

    proveedor = models.CharField(
        max_length=255,
        verbose_name='Proveedor'
    )

    area = models.ForeignKey(
        'core.Area',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='facturas',
        verbose_name='Área destino'
    )

    fecha_emision = models.DateField(
        verbose_name='Fecha de emisión'
    )

    fecha_vencimiento = models.DateField(
        verbose_name='Fecha de vencimiento'
    )

    valor = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
        verbose_name='Valor de la factura'
    )

    cargada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='facturas_cargadas',
        verbose_name='Cargada por'
    )

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        verbose_name='Estado'
    )

    fecha_creacion = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de creación'
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True,
        verbose_name='Última actualización'
    )

    eliminada_logicamente = models.BooleanField(
        default=False,
        verbose_name='Eliminada lógicamente'
    )

    eliminada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='facturas_eliminadas',
        verbose_name='Eliminada por'
    )

    fecha_eliminacion = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Fecha de eliminación'
    )

    motivo_eliminacion = models.TextField(
        blank=True,
        verbose_name='Motivo de eliminación'
    )

    estado_anterior_eliminacion = models.CharField(
        max_length=20,
        blank=True,
        verbose_name='Estado anterior a la eliminación'
    )

    class Meta:
        ordering = ['-fecha_creacion']
        verbose_name = 'Factura'
        verbose_name_plural = 'Facturas'
        constraints = [
            models.UniqueConstraint(
                fields=['numero_factura', 'proveedor'],
                condition=Q(eliminada_logicamente=False),
                name='uq_factura_numero_proveedor_activa'
            )
        ]

    def save(self, *args, **kwargs):
        if self.numero_factura:
            self.numero_factura = self.numero_factura.strip()
        if self.proveedor:
            self.proveedor = self.proveedor.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        sigla = f'[{self.area.sigla}] ' if self.area else ''
        return f'{sigla}{self.numero_factura} {self.proveedor}'


class DocumentoFactura(models.Model):

    factura = models.ForeignKey(
        Factura,
        on_delete=models.PROTECT,
        related_name='documentos',
        verbose_name='Factura'
    )

    solicitud = models.ForeignKey(
        'facturas.SolicitudAprobacion',
        on_delete=models.PROTECT,
        related_name='documentos_originales',
        null=True,
        blank=True,
        verbose_name='Intento de aprobación'
    )

    archivo = models.FileField(
        upload_to='facturas/documentos/%Y/%m/',
        verbose_name='Archivo'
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
        verbose_name = 'Documento de factura'
        verbose_name_plural = 'Documentos de facturas'

    def __str__(self):
        return self.nombre_original