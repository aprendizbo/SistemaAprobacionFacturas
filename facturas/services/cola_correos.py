from datetime import datetime, time, timedelta

from django.utils import timezone


def calcular_fecha_programada(fecha=None):
    """
    Determina cuándo debe enviarse un correo.

    Reglas:
    - Lunes a viernes: envío inmediato.
    - Sábados y domingos: envío el lunes a las 00:00.
    - No se excluyen festivos.
    """

    if fecha is None:
        fecha = timezone.now()

    if timezone.is_naive(fecha):
        fecha = timezone.make_aware(
            fecha,
            timezone.get_current_timezone()
        )

    fecha_local = timezone.localtime(fecha)

    # Si es un día entre lunes y viernes, se puede enviar inmediatamente.
    if fecha_local.weekday() < 5:
        return fecha_local

    # Sábado o domingo: programar para el próximo lunes a las 00:00.
    dias_hasta_lunes = 7 - fecha_local.weekday()
    fecha_lunes = fecha_local.date() + timedelta(
        days=dias_hasta_lunes
    )

    inicio_lunes = datetime.combine(
        fecha_lunes,
        time.min
    )

    return timezone.make_aware(
        inicio_lunes,
        timezone.get_current_timezone()
    )
