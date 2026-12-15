from facturas.models import AsignacionAprobador, Factura


def usuario_puede_ver_factura(usuario, factura):
    """
    Determina si un usuario puede consultar una factura.

    Administrador: todas las facturas.
    Cargador: únicamente las facturas que cargó.
    Aprobador: facturas asignadas a él (y de su área si tiene área asignada).
    Seguimiento: todas las facturas.
    """
    if not usuario.is_authenticated or not usuario.is_active:
        return False

    perfil = usuario.perfil

    if perfil in ("ADMINISTRADOR", "SEGUIMIENTO"):
        return True

    if perfil == "CARGADOR":
        return factura.cargada_por_id == usuario.pk

    if perfil == "APROBADOR":
        if usuario.area_id and factura.area_id and factura.area_id != usuario.area_id:
            return False
        return AsignacionAprobador.objects.filter(
            solicitud__factura=factura,
            aprobador=usuario,
        ).exists()

    return False


def facturas_visibles_para_usuario(usuario):
    """
    Devuelve las facturas que puede consultar el usuario.
    """
    if not usuario.is_authenticated or not usuario.is_active:
        return Factura.objects.none()

    perfil = usuario.perfil

    if perfil in ("ADMINISTRADOR", "SEGUIMIENTO"):
        return Factura.objects.all()

    if perfil == "CARGADOR":
        return Factura.objects.filter(
            cargada_por=usuario,
        )

    if perfil == "APROBADOR":
        qs = Factura.objects.filter(
            solicitudes_aprobacion__aprobadores_asignados__aprobador=usuario,
        )
        if usuario.area_id:
            qs = qs.filter(area_id=usuario.area_id)
        return qs.distinct()

    return Factura.objects.none()


def usuario_puede_ver_novedad(usuario, novedad):
    """
    La consulta de una novedad depende del acceso
    del usuario a la factura relacionada.
    """
    if not usuario.is_authenticated or not usuario.is_active:
        return False

    return usuario_puede_ver_factura(
        usuario,
        novedad.factura,
    )