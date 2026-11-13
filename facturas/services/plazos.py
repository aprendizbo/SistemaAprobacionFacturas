
from datetime import datetime, time, timedelta

from django.utils import timezone


def calcular_fecha_limite(fecha_inicio=None, dias_habiles=3):
    """
    Calcula la fecha límite de una solicitud de aprobación.

    Reglas:
    - El día de asignación no cuenta.
    - Se cuentan únicamente lunes a viernes.
    - No se excluyen festivos.
    - El vencimiento ocurre al finalizar el último día hábil.

    Retorna un datetime con zona horaria.
    """

    if dias_habiles < 1:
        raise ValueError("Los días hábiles deben ser mayores que cero.")

    if fecha_inicio is None:
        fecha_inicio = timezone.now()

    if timezone.is_naive(fecha_inicio):
        fecha_inicio = timezone.make_aware(
            fecha_inicio,
            timezone.get_current_timezone()
        )

    fecha_local = timezone.localtime(fecha_inicio)
    fecha_actual = fecha_local.date()

    dias_contados = 0

    while dias_contados < dias_habiles:
        fecha_actual += timedelta(days=1)

        # Sábado y domingo no cuentan como días hábiles.
        if fecha_actual.weekday() >= 5:
            continue

        dias_contados += 1

    fecha_limite = datetime.combine(
        fecha_actual,
        time.max
    )

    return timezone.make_aware(
        fecha_limite,
        timezone.get_current_timezone()
    )
