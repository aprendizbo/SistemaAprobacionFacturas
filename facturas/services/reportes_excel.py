from datetime import timedelta
from django.utils import timezone
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from core.models import Area
from facturas.models import Factura, SolicitudAprobacion


# Paleta corporativa Boccherini S.A.S.
COLOR_PRIMARIO = '0F1F38'
COLOR_SECUNDARIO = 'E8EEF5'
FILL_HEADER = PatternFill(start_color=COLOR_PRIMARIO, end_color=COLOR_PRIMARIO, fill_type='solid')
FILL_SUBHEADER = PatternFill(start_color=COLOR_SECUNDARIO, end_color=COLOR_SECUNDARIO, fill_type='solid')
FILL_APROBADA = PatternFill(start_color='D4EDDA', end_color='D4EDDA', fill_type='solid')
FILL_RECHAZADA = PatternFill(start_color='F8D7DA', end_color='F8D7DA', fill_type='solid')
FILL_PENDIENTE = PatternFill(start_color='FFF3CD', end_color='FFF3CD', fill_type='solid')
FILL_FINALIZADA = PatternFill(start_color='E2E8F0', end_color='E2E8F0', fill_type='solid')
FILL_VENCIDA = PatternFill(start_color='F5C6CB', end_color='F5C6CB', fill_type='solid')

FONT_TITULO = Font(name='Calibri', size=14, bold=True, color=COLOR_PRIMARIO)
FONT_SUBTITULO = Font(name='Calibri', size=10, italic=True, color='555555')
FONT_HEADER = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
FONT_BOLD = Font(name='Calibri', size=10, bold=True, color='111111')
FONT_NORMAL = Font(name='Calibri', size=10, color='222222')

BORDE_SUAVE = Border(
    left=Side(style='thin', color='D9D9D9'),
    right=Side(style='thin', color='D9D9D9'),
    top=Side(style='thin', color='D9D9D9'),
    bottom=Side(style='thin', color='D9D9D9'),
)

PREFIJOS_FORMULA = ('=', '+', '-', '@', '\t', '\r')


def _sanitizar_celda_excel(valor):
    """
    Previene inyección de fórmulas en Excel (CSV/XLSX Formula Injection)
    anteponiendo un apóstrofe si una cadena inicia con caracteres de fórmula.
    """
    if isinstance(valor, str) and valor.startswith(PREFIJOS_FORMULA):
        return f"'{valor}"
    return valor


def filtrar_facturas_reporte(area_id=None, periodo='TODO', estado='TODAS', fecha_inicio=None, fecha_fin=None):
    qs = Factura.objects.filter(
        eliminada_logicamente=False
    ).select_related('area', 'cargada_por')

    hoy = timezone.localdate()

    if area_id and str(area_id) != 'TODAS':
        qs = qs.filter(area_id=area_id)

    if periodo == 'SEMANA':
        inicio_semana = hoy - timedelta(days=hoy.weekday())
        qs = qs.filter(fecha_creacion__date__gte=inicio_semana)
    elif periodo == 'MES':
        qs = qs.filter(fecha_creacion__year=hoy.year, fecha_creacion__month=hoy.month)
    elif periodo == 'RANGO' and fecha_inicio and fecha_fin:
        qs = qs.filter(fecha_creacion__date__range=[fecha_inicio, fecha_fin])

    if estado and estado != 'TODAS':
        qs = qs.filter(estado=estado)

    return qs.order_by('-fecha_creacion')


def _ajustar_columnas(ws, fila_inicio=3):
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.row >= fila_inicio and cell.value is not None:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 45)


def _escribir_tabla_facturas(ws, facturas_qs, titulo, subtitulo, fila_inicio=4):
    ws.merge_cells('A1:K1')
    ws['A1'] = titulo
    ws['A1'].font = FONT_TITULO
    ws['A1'].alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[1].height = 24

    ws.merge_cells('A2:K2')
    ws['A2'] = subtitulo
    ws['A2'].font = FONT_SUBTITULO
    ws.row_dimensions[2].height = 18

    headers = [
        'N° Factura', 'Proveedor', 'Sigla', 'Área',
        'Fecha Emisión', 'Fecha Vencimiento', 'Valor ($)',
        'Estado', 'Cargada Por', 'Decidido Por', 'Observación / Motivo'
    ]

    for col_idx, texto in enumerate(headers, start=1):
        cell = ws.cell(row=fila_inicio, column=col_idx, value=texto)
        cell.fill = FILL_HEADER
        cell.font = FONT_HEADER
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = BORDE_SUAVE
    ws.row_dimensions[fila_inicio].height = 22

    fila_actual = fila_inicio + 1
    total_valor = 0.0
    total_aprobadas = 0
    total_rechazadas = 0
    total_pendientes = 0
    total_finalizadas = 0

    for f in facturas_qs:
        ultima_sol = SolicitudAprobacion.objects.filter(
            factura=f
        ).select_related('decidido_por').order_by('-numero_intento').first()

        decidido_por = (
            ultima_sol.decidido_por.get_full_name() or ultima_sol.decidido_por.username
            if ultima_sol and ultima_sol.decidido_por else 'Pendiente'
        )
        observacion = ultima_sol.comentario if ultima_sol and ultima_sol.comentario else 'Sin observaciones'

        valores = [
            _sanitizar_celda_excel(f.numero_factura),
            _sanitizar_celda_excel(f.proveedor),
            _sanitizar_celda_excel(f.area.sigla if f.area else 'SIN ÁREA'),
            _sanitizar_celda_excel(f.area.nombre if f.area else 'Sin asignar'),
            f.fecha_emision.strftime('%Y-%m-%d'),
            f.fecha_vencimiento.strftime('%Y-%m-%d'),
            float(f.valor),
            f.estado,
            _sanitizar_celda_excel(f.cargada_por.get_full_name() or f.cargada_por.username),
            _sanitizar_celda_excel(decidido_por),
            _sanitizar_celda_excel(observacion),
        ]

        for col_idx, val in enumerate(valores, start=1):
            c = ws.cell(row=fila_actual, column=col_idx, value=val)
            c.font = FONT_NORMAL
            c.border = BORDE_SUAVE

            if col_idx in (3, 5, 6):
                c.alignment = Alignment(horizontal='center')
            elif col_idx == 7:
                c.number_format = '$ #,##0.00'
                c.alignment = Alignment(horizontal='right')
            elif col_idx == 8:
                c.alignment = Alignment(horizontal='center')
                c.font = FONT_BOLD
                if f.estado == Factura.Estado.APROBADA:
                    c.fill = FILL_APROBADA
                    total_aprobadas += 1
                elif f.estado == Factura.Estado.RECHAZADA:
                    c.fill = FILL_RECHAZADA
                    total_rechazadas += 1
                elif f.estado == Factura.Estado.FINALIZADA:
                    c.fill = FILL_FINALIZADA
                    total_finalizadas += 1
                elif f.estado == Factura.Estado.VENCIDA:
                    c.fill = FILL_VENCIDA
                else:
                    c.fill = FILL_PENDIENTE
                    total_pendientes += 1

        total_valor += float(f.valor)
        fila_actual += 1

    # Fila de totales
    ws.cell(row=fila_actual, column=6, value='TOTAL:').font = FONT_BOLD
    ws.cell(row=fila_actual, column=6).alignment = Alignment(horizontal='right')

    celda_total = ws.cell(row=fila_actual, column=7, value=total_valor)
    celda_total.font = FONT_BOLD
    celda_total.number_format = '$ #,##0.00'
    celda_total.fill = FILL_SUBHEADER

    resumen_txt = (
        f'{facturas_qs.count()} facturas '
        f'(Aprob: {total_aprobadas} | Rech: {total_rechazadas} | '
        f'Pend: {total_pendientes} | Fin: {total_finalizadas})'
    )
    ws.cell(row=fila_actual, column=8, value=resumen_txt).font = FONT_BOLD

    ws.freeze_panes = f'A{fila_inicio + 1}'
    _ajustar_columnas(ws, fila_inicio=fila_inicio)


def generar_excel_facturas(area_id=None, periodo='TODO', estado='TODAS', fecha_inicio=None, fecha_fin=None):
    wb = openpyxl.Workbook()
    facturas_qs = filtrar_facturas_reporte(area_id, periodo, estado, fecha_inicio, fecha_fin)
    fecha_gen = timezone.localtime().strftime('%Y-%m-%d %H:%M')
    subtitulo = f'Generado el {fecha_gen} | Periodo: {periodo} | Estado: {estado}'

    # 1) Reporte de un Área específica -> 1 sola pestaña con su SIGLA
    if area_id and str(area_id) != 'TODAS':
        area = Area.objects.get(pk=area_id)
        ws = wb.active
        ws.title = area.sigla[:31]
        _escribir_tabla_facturas(
            ws,
            facturas_qs,
            titulo=f'CONTROL DE FACTURAS - {area.nombre.upper()} ({area.sigla})',
            subtitulo=subtitulo,
        )
        nombre_archivo = f'Facturas_{area.sigla}_{timezone.localdate()}.xlsx'
        return wb, nombre_archivo

    # 2) Reporte General -> Pestaña CONSOLIDADO + 1 pestaña por cada SIGLA activa
    ws_general = wb.active
    ws_general.title = 'CONSOLIDADO'
    _escribir_tabla_facturas(
        ws_general,
        facturas_qs,
        titulo='REPORTE GENERAL DE FACTURAS - TODAS LAS ÁREAS',
        subtitulo=subtitulo,
    )

    for area in Area.objects.filter(activa=True).order_by('sigla'):
        facturas_area = facturas_qs.filter(area=area)
        ws_area = wb.create_sheet(title=area.sigla[:31])
        _escribir_tabla_facturas(
            ws_area,
            facturas_area,
            titulo=f'ÁREA: {area.nombre.upper()} ({area.sigla})',
            subtitulo=subtitulo,
        )

    nombre_archivo = f'Facturas_General_Areas_{timezone.localdate()}.xlsx'
    return wb, nombre_archivo