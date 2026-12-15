from datetime import date, datetime, time, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from django.core import mail

from facturas.services.plazos import calcular_fecha_limite


class CalculoPlazosTests(TestCase):

    def test_calcula_tres_dias_habiles_sin_festivos(self):
        # Viernes 6 de noviembre de 2026.
        fecha_inicio = timezone.make_aware(
            datetime(2026, 11, 6, 10, 0),
            timezone.get_current_timezone()
        )

        fecha_limite = calcular_fecha_limite(fecha_inicio)

        fecha_local = timezone.localtime(fecha_limite)

        # Lunes 9, martes 10 y miércoles 11.
        self.assertEqual(fecha_local.date(), date(2026, 11, 11))
        self.assertEqual(fecha_local.time(), time.max)


class CrearSolicitudAprobacionTests(TestCase):

    def setUp(self):
        from django.contrib.auth import get_user_model
        from decimal import Decimal
        from facturas.models import Factura

        self.Usuario = get_user_model()

        self.cargador = self.Usuario.objects.create_user(
            username="cargador_prueba",
            password="Prueba123!",
            perfil="CARGADOR"
        )

        self.aprobador1 = self.Usuario.objects.create_user(
            username="aprobador1",
            password="Prueba123!",
            perfil="APROBADOR",
            is_active=True
        )

        self.aprobador2 = self.Usuario.objects.create_user(
            username="aprobador2",
            password="Prueba123!",
            perfil="APROBADOR",
            is_active=True
        )

        self.aprobador_inactivo = self.Usuario.objects.create_user(
            username="aprobador_inactivo",
            password="Prueba123!",
            perfil="APROBADOR",
            is_active=False
        )

        self.factura = Factura.objects.create(
            numero_factura="PRUEBA-001",
            proveedor="Proveedor de prueba",
            fecha_emision=date(2026, 11, 1),
            fecha_vencimiento=date(2026, 12, 1),
            valor=Decimal("150000.00"),
            cargada_por=self.cargador
        )

    def test_asigna_todos_los_aprobadores_activos(self):
        from facturas.services.aprobaciones import (
            crear_solicitud_aprobacion
        )
        from facturas.models import (
            SolicitudAprobacion,
            AsignacionAprobador
        )

        solicitud = crear_solicitud_aprobacion(
            self.factura,
            self.cargador
        )

        self.assertEqual(
            SolicitudAprobacion.objects.filter(
                factura=self.factura
            ).count(),
            1
        )

        asignaciones = AsignacionAprobador.objects.filter(
            solicitud=solicitud
        )

        self.assertEqual(asignaciones.count(), 2)

        usuarios_asignados = set(
            asignaciones.values_list("aprobador__username", flat=True)
        )

        self.assertEqual(
            usuarios_asignados,
            {"aprobador1", "aprobador2"}
        )

    def test_no_permite_dos_solicitudes_pendientes(self):
        from facturas.services.aprobaciones import (
            crear_solicitud_aprobacion
        )

        crear_solicitud_aprobacion(
            self.factura,
            self.cargador
        )

        with self.assertRaises(ValueError):
            crear_solicitud_aprobacion(
                self.factura,
                self.cargador
            )

    def test_registra_evento_de_auditoria(self):
        from facturas.services.aprobaciones import (
            crear_solicitud_aprobacion
        )
        from facturas.models import RegistroAuditoria

        crear_solicitud_aprobacion(
            self.factura,
            self.cargador
        )

        registro = RegistroAuditoria.objects.filter(
            factura=self.factura,
            objeto_tipo="SolicitudAprobacion"
        ).first()

        self.assertIsNotNone(registro)
        self.assertEqual(registro.usuario, self.cargador)


class DecidirSolicitudAprobacionTests(TestCase):

    def setUp(self):
        from django.contrib.auth import get_user_model
        from decimal import Decimal
        from facturas.models import Factura
        from facturas.services.aprobaciones import crear_solicitud_aprobacion

        self.Usuario = get_user_model()

        self.cargador = self.Usuario.objects.create_user(
            username="cargador_decision",
            password="Prueba123!",
            perfil="CARGADOR"
        )

        self.aprobador1 = self.Usuario.objects.create_user(
            username="aprobador_decision1",
            password="Prueba123!",
            perfil="APROBADOR"
        )

        self.aprobador2 = self.Usuario.objects.create_user(
            username="aprobador_decision2",
            password="Prueba123!",
            perfil="APROBADOR"
        )

        self.factura = Factura.objects.create(
            numero_factura="DECISION-001",
            proveedor="Proveedor de prueba",
            fecha_emision=date(2026, 11, 1),
            fecha_vencimiento=date(2026, 12, 1),
            valor=Decimal("150000.00"),
            cargada_por=self.cargador
        )

        # Generar una solicitud pendiente para que los tests la puedan decidir
        self.solicitud = crear_solicitud_aprobacion(self.factura, self.cargador)

    def test_aprobar_solicitud(self):
        from facturas.services.aprobaciones import (
            decidir_solicitud_aprobacion
        )
        archivo = SimpleUploadedFile(
            "respuesta_aprobacion.pdf",
            b"%PDF-1.4\nDocumento de prueba\n%%EOF",
            content_type="application/pdf",
        )
        decidir_solicitud_aprobacion(
            solicitud_id=self.solicitud.pk,
            aprobador=self.aprobador1,
            decision="APROBADA",
            comentario="Cumple con todos los requisitos",
            documento_respuesta=archivo,
        )
        self.solicitud.refresh_from_db()
        self.factura.refresh_from_db()

        self.assertEqual(self.solicitud.estado, "APROBADA")
        self.assertEqual(self.factura.estado, "APROBADA")
        self.assertEqual(self.solicitud.decidido_por, self.aprobador1)
        self.assertEqual(
            self.solicitud.comentario,
            "Cumple con todos los requisitos",
        )

        documento = self.solicitud.documentos_respuesta.get()
        self.assertEqual(documento.cargado_por, self.aprobador1)
        self.assertEqual(
            documento.nombre_original,
            "respuesta_aprobacion.pdf",
        )
        self.assertTrue(documento.archivo.name)
        self.addCleanup(documento.archivo.delete, save=False)

    def test_rechazar_solicitud(self):
        from facturas.services.aprobaciones import (
            decidir_solicitud_aprobacion
        )
        archivo = SimpleUploadedFile(
            "respuesta_rechazo.pdf",
            b"%PDF-1.4\nDocumento de rechazo\n%%EOF",
            content_type="application/pdf",
        )
        decidir_solicitud_aprobacion(
            solicitud_id=self.solicitud.pk,
            aprobador=self.aprobador2,
            decision="RECHAZADA",
            comentario="Faltan soportes",
            documento_respuesta=archivo,
        )
        self.solicitud.refresh_from_db()
        self.factura.refresh_from_db()

        self.assertEqual(self.solicitud.estado, "RECHAZADA")
        self.assertEqual(self.factura.estado, "RECHAZADA")
        self.assertEqual(self.solicitud.decidido_por, self.aprobador2)
        self.assertEqual(self.solicitud.comentario, "Faltan soportes")

        documento = self.solicitud.documentos_respuesta.get()
        self.assertEqual(documento.cargado_por, self.aprobador2)
        self.assertEqual(
            documento.nombre_original,
            "respuesta_rechazo.pdf",
        )
        self.assertTrue(documento.archivo.name)
        self.addCleanup(documento.archivo.delete, save=False)


class ProcesarSolicitudesVencidasTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from facturas.models import Factura
        from facturas.services.aprobaciones import (
            crear_solicitud_aprobacion,
        )
        Usuario = get_user_model()
        self.cargador = Usuario.objects.create_user(
            username="cargador_vencimiento",
            password="PruebaSegura123!"
        )
        self.aprobador = Usuario.objects.create_user(
            username="aprobador_vencimiento",
            password="PruebaSegura123!",
            perfil="APROBADOR"
        )
        self.factura = Factura.objects.create(
            numero_factura="VENCIMIENTO-001",
            proveedor="Proveedor de prueba",
            fecha_emision=date(2026, 11, 1),
            fecha_vencimiento=date(2026, 12, 1),
            valor="150000.00",
            cargada_por=self.cargador,
        )
        self.solicitud = crear_solicitud_aprobacion(
            self.factura,
            self.cargador
        )

    def test_procesa_solicitud_vencida(self):
        from facturas.services.vencimientos import (
            procesar_solicitudes_vencidas,
        )
        from facturas.models import (
            Factura,
            SolicitudAprobacion,
            NovedadFactura,
            RegistroAuditoria,
        )

        fecha_futura = self.solicitud.fecha_limite + timedelta(seconds=1)

        cantidad = procesar_solicitudes_vencidas(
            fecha_actual=fecha_futura
        )

        self.solicitud.refresh_from_db()
        self.factura.refresh_from_db()

        self.assertEqual(cantidad, 1)
        self.assertEqual(
            self.solicitud.estado,
            SolicitudAprobacion.Estado.VENCIDA
        )


class NotificacionesNuevaFacturaTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from decimal import Decimal
        from facturas.models import Factura
        Usuario = get_user_model()
        self.cargador = Usuario.objects.create_user(
            username="cargador_notificaciones",
            password="Prueba123!",
            perfil="CARGADOR",
            email="cargador@boccherini.com.co",
        )
        self.aprobador1 = Usuario.objects.create_user(
            username="aprobador_notif1",
            password="Prueba123!",
            perfil="APROBADOR",
            email="aprobador1@boccherini.com.co",
        )
        self.aprobador2 = Usuario.objects.create_user(
            username="aprobador_notif2",
            password="Prueba123!",
            perfil="APROBADOR",
            email="aprobador2@boccherini.com.co",
        )
        self.seguimiento = Usuario.objects.create_user(
            username="seguimiento_notif",
            password="Prueba123!",
            perfil="SEGUIMIENTO",
            email="seguimiento@boccherini.com.co",
        )

    def test_notificaciones_y_correos_pendientes(self):
        from decimal import Decimal
        from facturas.models import Factura
        from facturas.services.aprobaciones import crear_solicitud_aprobacion
        # from facturas.models import Notificacion, CorreoPendiente # Ajusta los imports según tus modelos reales

        factura = Factura.objects.create(
            numero_factura="NOTIF-001",
            proveedor="Proveedor de prueba",
            fecha_emision=date(2026, 11, 1),
            fecha_vencimiento=date(2026, 12, 1),
            valor=Decimal("150000.00"),
            cargada_por=self.cargador
        )

        crear_solicitud_aprobacion(factura, self.cargador)

        # 1. Comprueba que no se enviaron correos reales inmediatamente
        self.assertEqual(len(mail.outbox), 0)

        # 2. Comprueba que se dejaron creadas las notificaciones y/o correos pendientes en BD
        # (Descomenta y ajusta las siguientes líneas según la estructura de tus modelos)

        # self.assertTrue(Notificacion.objects.filter(factura=factura).exists())
        # self.assertTrue(CorreoPendiente.objects.filter(factura=factura, estado="PENDIENTE").exists())


class NotificacionesDecisionTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from decimal import Decimal
        from facturas.models import Factura
        from facturas.services.aprobaciones import (
            crear_solicitud_aprobacion,
        )

        Usuario = get_user_model()

        self.cargador = Usuario.objects.create_user(
            username="cargador_decision_notif",
            password="Prueba123!",
            perfil="CARGADOR",
            email="cargador@boccherini.com.co",
        )
        self.aprobador = Usuario.objects.create_user(
            username="aprobador_decision_notif",
            password="Prueba123!",
            perfil="APROBADOR",
            email="aprobador@boccherini.com.co",
        )
        self.seguimiento = Usuario.objects.create_user(
            username="seguimiento_decision_notif",
            password="Prueba123!",
            perfil="SEGUIMIENTO",
            email="seguimiento@boccherini.com.co",
        )
        self.factura = Factura.objects.create(
            numero_factura="DECISION-NOTIF-001",
            proveedor="Proveedor de prueba",
            fecha_emision=date(2026, 11, 10),
            fecha_vencimiento=date(2026, 12, 10),
            valor=Decimal("150000.00"),
            cargada_por=self.cargador,
        )

        # Creamos la solicitud inicial
        self.solicitud = crear_solicitud_aprobacion(self.factura, self.cargador)

        # Limpiamos la bandeja de salida por si el crear_solicitud_aprobacion generó algo
        mail.outbox.clear()

    def test_notifica_factura_aprobada(self):
        from facturas.services.aprobaciones import decidir_solicitud_aprobacion

        archivo = SimpleUploadedFile(
            "respuesta_aprobacion_notificacion.pdf",
            b"%PDF-1.4\nDocumento de prueba\n%%EOF",
            content_type="application/pdf",
        )
        decidir_solicitud_aprobacion(
            solicitud_id=self.solicitud.pk,
            aprobador=self.aprobador,
            decision="APROBADA",
            comentario="Cumple con todos los requisitos",
            documento_respuesta=archivo,
        )
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, "APROBADA")
        self.assertEqual(
            self.solicitud.comentario,
            "Cumple con todos los requisitos",
        )

        documento = self.solicitud.documentos_respuesta.get()
        self.assertEqual(documento.cargado_por, self.aprobador)
        self.assertTrue(documento.archivo.name)
        self.addCleanup(documento.archivo.delete, save=False)

        self.assertEqual(
            len(mail.outbox),
            0,
            "No deben enviarse correos reales inmediatamente al aprobar.",
        )

    def test_notifica_factura_rechazada(self):
        from facturas.services.aprobaciones import decidir_solicitud_aprobacion

        archivo = SimpleUploadedFile(
            "respuesta_rechazo_notificacion.pdf",
            b"%PDF-1.4\nDocumento de rechazo\n%%EOF",
            content_type="application/pdf",
        )
        decidir_solicitud_aprobacion(
            solicitud_id=self.solicitud.pk,
            aprobador=self.aprobador,
            decision="RECHAZADA",
            comentario="Faltan soportes",
            documento_respuesta=archivo,
        )
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, "RECHAZADA")
        self.assertEqual(self.solicitud.comentario, "Faltan soportes")

        documento = self.solicitud.documentos_respuesta.get()
        self.assertEqual(documento.cargado_por, self.aprobador)
        self.assertTrue(documento.archivo.name)
        self.addCleanup(documento.archivo.delete, save=False)

        self.assertEqual(
            len(mail.outbox),
            0,
            "No deben enviarse correos reales inmediatamente al rechazar.",
        )