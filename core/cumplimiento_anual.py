"""
Foto del cumplimiento anual (ver core/models/cumplimiento.py).

- guardar_foto(): guarda el programa del año en curso con su estado. Se llama
  desde Empresa.recalcular_stats_dashboard() reutilizando las proyecciones que
  ya calcula, y desde el comando foto_cumplimiento_anual.
- actualizar_cierre(): en enero marca como realizadas las actividades del año
  anterior que se registraron tarde; lo que quedó pendiente pasa a No Cumplido.
- datos_tortas() / detalle(): lo que muestra el dashboard al elegir un año.
"""
import logging
from collections import Counter
from datetime import date

from .models import Calibracion, Comprobacion, Equipo, Mantenimiento
from .models.cumplimiento import CumplimientoAnual, TIPOS, fecha_limite_correccion

logger = logging.getLogger(__name__)

REALIZADO = 'Realizado'
NO_CUMPLIDO = 'No Cumplido'
PENDIENTE = 'Pendiente/Programado'

_MODELO_Y_CAMPO = {
    'calibracion': (Calibracion, 'fecha_calibracion'),
    'mantenimiento': (Mantenimiento, 'fecha_mantenimiento'),
    'comprobacion': (Comprobacion, 'fecha_comprobacion'),
}


def _item(act):
    equipo = act['equipo']
    return {
        'equipo_id': equipo.id,
        'codigo': equipo.codigo_interno,
        'nombre': equipo.nombre,
        'estado_equipo': equipo.estado,
        'fecha_programada': act['fecha_programada'].isoformat(),
        'status': act['status'],
        'justificacion': act.get('justificacion', ''),
    }


def _mantenimientos_por_tipo(empresa, anio):
    tipos = Mantenimiento.objects.filter(
        equipo__empresa=empresa, fecha_mantenimiento__year=anio,
    ).values_list('tipo_mantenimiento', flat=True)
    return dict(Counter(t or 'Sin tipo' for t in tipos))


def guardar_foto(empresa, anio, cal_proj, mant_proj, comp_proj):
    """Guarda (o reemplaza) la foto de `anio` con las proyecciones dadas."""
    detalle = {
        'calibracion': [_item(a) for a in cal_proj],
        'mantenimiento': [_item(a) for a in mant_proj],
        'comprobacion': [_item(a) for a in comp_proj],
    }
    foto, _ = CumplimientoAnual.objects.update_or_create(
        empresa=empresa, anio=anio,
        defaults={
            'detalle': detalle,
            'mantenimientos_por_tipo': _mantenimientos_por_tipo(empresa, anio),
        },
    )
    return foto


def tomar_foto_desde_datos(empresa, anio, hoy=None):
    """Calcula el programa de `anio` con los datos actuales y lo guarda."""
    from .views.dashboard import (
        get_projected_activities_for_year, get_projected_maintenance_compliance_for_year,
    )
    hoy = hoy or date.today()
    equipos = empresa.equipos.select_related('baja_registro')
    return guardar_foto(
        empresa, anio,
        get_projected_activities_for_year(equipos, 'calibracion', anio, hoy),
        get_projected_maintenance_compliance_for_year(equipos, anio, hoy),
        get_projected_activities_for_year(equipos, 'comprobacion', anio, hoy),
    )


def actualizar_cierre(foto, hoy=None):
    """
    Año ya terminado: hasta el 31 de enero lo registrado tarde cuenta como
    realizado; lo que siga pendiente queda No Cumplido (el año ya pasó).
    Devuelve True si cambió algo.
    """
    from .views.dashboard import get_justificacion_incumplimiento

    hoy = hoy or date.today()
    if foto.anio >= hoy.year:
        return False
    corregible = hoy <= fecha_limite_correccion(foto.anio)
    cambio = False
    nuevos_no_cumplidos = []

    for tipo in TIPOS:
        items = foto.items(tipo)
        if not items:
            continue
        realizadas = set()
        if corregible:
            modelo, campo = _MODELO_Y_CAMPO[tipo]
            realizadas = set(modelo.objects.filter(
                equipo_id__in={i['equipo_id'] for i in items},
                **{f'{campo}__year': foto.anio},
            ).values_list('equipo_id', f'{campo}__month'))
        for item in items:
            if item['status'] == REALIZADO:
                continue
            mes = int(item['fecha_programada'][5:7])
            if (item['equipo_id'], mes) in realizadas:
                item['status'] = REALIZADO
                item['justificacion'] = ''
                cambio = True
            elif item['status'] == PENDIENTE:
                item['status'] = NO_CUMPLIDO
                nuevos_no_cumplidos.append(item)
                cambio = True

    if nuevos_no_cumplidos:
        equipos = Equipo.objects.select_related('baja_registro').in_bulk(
            {i['equipo_id'] for i in nuevos_no_cumplidos})
        for item in nuevos_no_cumplidos:
            equipo = equipos.get(item['equipo_id'])
            if equipo:
                item['justificacion'] = get_justificacion_incumplimiento(equipo, NO_CUMPLIDO)

    if corregible:
        por_tipo = _mantenimientos_por_tipo(foto.empresa, foto.anio)
        if por_tipo != foto.mantenimientos_por_tipo:
            foto.mantenimientos_por_tipo = por_tipo
            cambio = True

    if cambio:
        foto.save(update_fields=['detalle', 'mantenimientos_por_tipo', 'actualizado_en'])
    return cambio


def cerrar_anio_anterior(empresa, hoy=None):
    """
    En enero: actualiza la foto del año anterior. Si no existe (nadie entró en
    diciembre y el comando no corrió), la reconstruye con los datos actuales:
    es lo mejor posible, pero si ya hay actividades del año nuevo puede salir
    incompleta.
    """
    hoy = hoy or date.today()
    if hoy > fecha_limite_correccion(hoy.year - 1):
        return None
    anio = hoy.year - 1
    foto = CumplimientoAnual.objects.filter(empresa=empresa, anio=anio).first()
    if foto is None:
        logger.warning(f"Sin foto de cumplimiento {anio} para empresa {empresa.id}: se reconstruye")
        foto = tomar_foto_desde_datos(empresa, anio, hoy)
    actualizar_cierre(foto, hoy)
    return foto


def anios_disponibles(empresa, hoy=None):
    """Años ya terminados con foto guardada, del más reciente al más antiguo."""
    if empresa is None:
        return []
    hoy = hoy or date.today()
    return list(CumplimientoAnual.objects.filter(empresa=empresa, anio__lt=hoy.year)
                .order_by('-anio').values_list('anio', flat=True))


def obtener_foto(empresa, anio, hoy=None):
    foto = CumplimientoAnual.objects.filter(empresa=empresa, anio=anio).select_related('empresa').first()
    if foto is not None:
        actualizar_cierre(foto, hoy)
    return foto


def datos_tortas(foto):
    """Mismo formato que la API tortas_rango para reusar el dibujo de las tortas."""
    from .views.dashboard import _process_projected_activities_for_pie
    por_tipo = foto.mantenimientos_por_tipo or {}
    return {
        'cal': _process_projected_activities_for_pie(foto.items('calibracion'), 'cal'),
        'mant': _process_projected_activities_for_pie(foto.items('mantenimiento'), 'mant'),
        'comp': _process_projected_activities_for_pie(foto.items('comprobacion'), 'comp'),
        'mant_tipo': {'labels': list(por_tipo.keys()), 'data': list(por_tipo.values())},
        'anio': foto.anio,
        'congelado': foto.congelado,
    }


def detalle(foto, tipo, status=None):
    """Filas del modal de detalle (mismo formato que get_chart_details)."""
    filas = []
    for item in foto.items(tipo):
        if status and item['status'] != status:
            continue
        y, m, d = item['fecha_programada'].split('-')
        filas.append({
            'codigo': item['codigo'],
            'nombre': item['nombre'],
            'estado_equipo': item['estado_equipo'],
            'fecha_programada': f'{d}/{m}/{y}',
            'status': item['status'],
            'justificacion': item['justificacion'],
        })
    return filas
