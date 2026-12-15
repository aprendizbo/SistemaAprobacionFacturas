from django.db import models


class Area(models.Model):
    nombre = models.CharField(
        max_length=100,
        unique=True,
        verbose_name='Nombre del área'
    )
    sigla = models.CharField(
        max_length=10,
        unique=True,
        verbose_name='Sigla (Libro Excel)',
        help_text='Ej: SIS, COM, MANT. Se usará como nombre de hoja en Excel.'
    )
    centro_costo = models.CharField(
        max_length=30,
        blank=True,
        null=True,
        verbose_name='Centro de costo'
    )
    activa = models.BooleanField(
        default=True,
        verbose_name='Área activa'
    )
    fecha_creacion = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de creación'
    )

    class Meta:
        ordering = ['nombre']
        verbose_name = 'Área'
        verbose_name_plural = 'Áreas'

    def save(self, *args, **kwargs):
        # Normaliza la sigla en mayúsculas y evita caracteres prohibidos en pestañas de Excel
        if self.sigla:
            for char in ['/', '\\', '?', '*', '[', ']', ':']:
                self.sigla = self.sigla.replace(char, '-')
            self.sigla = self.sigla.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.sigla} - {self.nombre}"