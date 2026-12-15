from facturas.models import RegistroAuditoria


def obtener_ip_cliente(request):
    if not request:
        return None
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def registrar_auditoria(
    usuario,
    accion,
    descripcion,
    objeto=None,
    factura=None,
    datos=None,
    request=None
):
    payload = dict(datos or {})
    if request:
        payload['ip_origen'] = obtener_ip_cliente(request)
        payload['navegador'] = request.META.get('HTTP_USER_AGENT', '')[:150]

    return RegistroAuditoria.objects.create(
        usuario=usuario,
        factura=factura,
        accion=accion,
        objeto_tipo=objeto.__class__.__name__ if objeto else '',
        objeto_id=str(objeto.pk) if objeto and objeto.pk else '',
        descripcion=descripcion,
        datos=payload,
    )