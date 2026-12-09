# core/views/dashboard.py
# Views relacionadas con el dashboard y métricas generales

from .base import *
import json
import logging
from django.core.cache import cache

logger = logging.getLogger(__name__)
from ..constants import (
    ESTADO_ACTIVO, ESTADO_INACTIVO, ESTADO_DE_BAJA,
    PRESTAMO_ACTIVO, PRESTAMO_DEVUELTO,
)


def get_justificacion_incumplimiento(equipo, status):
    """
    Obtiene la justificación del incumplimiento según el estado del equipo y el status de la actividad.

    Lógica:
    - Si estado_equipo == 'Inactivo' → equipo.observaciones
    - Si estado_equipo == 'De Baja' → baja_registro.razon_baja + observaciones
    - Si estado_equipo == 'Activo' AND status == 'No Cumplido' → equipo.observaciones
    """
    justificacion = ""

    # Solo agregar justificación si no se cumplió
    if status != 'No Cumplido':
        return justificacion

    estado = equipo.estado

    if estado == ESTADO_INACTIVO:
        justificacion = equipo.observaciones or "Equipo inactivo sin observaciones registradas"

    elif estado == ESTADO_DE_BAJA:
        # Buscar registro de baja
        if hasattr(equipo, 'baja_registro') and equipo.baja_registro:
            baja = equipo.baja_registro
            justificacion = f"BAJA: {baja.razon_baja}"
            if baja.observaciones:
                justificacion += f" | {baja.observaciones}"
        else:
            justificacion = "Equipo dado de baja sin registro detallado"

    elif estado == ESTADO_ACTIVO:
        justificacion = equipo.observaciones or "Equipo activo - no cumplió sin observaciones registradas"

    else:
        # Otros estados (En Calibración, En Mantenimiento, etc.)
        justificacion = equipo.observaciones or f"Estado: {estado}"

    return justificacion


def get_projected_activities_for_year(equipos_queryset, activity_type, year, today):
    """
    Obtiene las actividades proyectadas para el año especificado

    Jerarquía de fechas:
    1. Última actividad del tipo específico
    2. Última calibración (si no hay actividad del tipo)
    3. Fecha de adquisición
    4. NUNCA fecha de registro

    Incluye equipos De Baja/Inactivos del año actual para cumplimiento correcto:
    - Equipo De Baja: actividades desde fecha_baja → No Cumplido; año anterior → excluido
    - Equipo Inactivo: fechas pasadas no realizadas → No Cumplido; fechas futuras → Pendiente

    OPTIMIZACIÓN: Pre-fetch bulk — 2-3 queries total independiente del número de equipos.
    Elimina el N+1 anterior (1 query por equipo × fecha programada).
    """
    from django.db.models import Max

    equipos = list(equipos_queryset)
    if not equipos:
        return []

    equipo_ids = [e.id for e in equipos]

    # ── Pre-fetch 1: última actividad por equipo (para plan_start_date) ──
    # ── Pre-fetch 2: actividades del año → set O(1) para lookup ──────────
    if activity_type == 'calibracion':
        ultimas = dict(
            Calibracion.objects.filter(equipo_id__in=equipo_ids)
            .values('equipo_id')
            .annotate(u=Max('fecha_calibracion'))
            .values_list('equipo_id', 'u')
        )
        realizadas_set = set(
            Calibracion.objects.filter(
                equipo_id__in=equipo_ids,
                fecha_calibracion__year=year,
            ).values_list('equipo_id', 'fecha_calibracion__month')
        )
    elif activity_type == 'comprobacion':
        ultimas = dict(
            Comprobacion.objects.filter(equipo_id__in=equipo_ids)
            .values('equipo_id')
            .annotate(u=Max('fecha_comprobacion'))
            .values_list('equipo_id', 'u')
        )
        ultimas_cal = dict(
            Calibracion.objects.filter(equipo_id__in=equipo_ids)
            .values('equipo_id')
            .annotate(u=Max('fecha_calibracion'))
            .values_list('equipo_id', 'u')
        )
        realizadas_set = set(
            Comprobacion.objects.filter(
                equipo_id__in=equipo_ids,
                fecha_comprobacion__year=year,
            ).values_list('equipo_id', 'fecha_comprobacion__month')
        )
    else:
        return []

    projected_activities = []

    for equipo in equipos:
        if activity_type == 'calibracion':
            if not equipo.frecuencia_calibracion_meses:
                continue
            freq = int(equipo.frecuencia_calibracion_meses)
            plan_start_date = ultimas.get(equipo.id) or equipo.fecha_adquisicion
            if not plan_start_date:
                continue
        else:  # comprobacion
            if not equipo.frecuencia_comprobacion_meses:
                continue
            freq = int(equipo.frecuencia_comprobacion_meses)
            plan_start_date = (
                ultimas.get(equipo.id)
                or ultimas_cal.get(equipo.id)
                or equipo.fecha_adquisicion
            )
            if not plan_start_date:
                continue

        if freq <= 0:
            continue

        # --- Determinar restricción por baja ---
        fecha_baja = None

        if equipo.estado == ESTADO_DE_BAJA:
            if hasattr(equipo, 'baja_registro') and equipo.baja_registro:
                fecha_baja = equipo.baja_registro.fecha_baja
                if fecha_baja.year < year:
                    continue
            else:
                continue
        # ----------------------------------------

        current_date = plan_start_date
        while current_date.year < year:
            current_date += relativedelta(months=freq)

        while current_date.year == year:
            realizadas = (equipo.id, current_date.month) in realizadas_set

            if realizadas:
                status = 'Realizado'
            elif fecha_baja and current_date >= fecha_baja:
                status = 'No Cumplido'
            elif current_date < today:
                status = 'No Cumplido'
            else:
                status = 'Pendiente/Programado'

            projected_activities.append({
                'equipo': equipo,
                'fecha_programada': current_date,
                'status': status,
                'justificacion': get_justificacion_incumplimiento(equipo, status),
            })

            current_date += relativedelta(months=freq)

    return projected_activities


def get_projected_maintenance_compliance_for_year(equipos_queryset, year, today):
    """
    Obtiene el cumplimiento de mantenimientos proyectados para el año

    Jerarquía de fechas:
    1. Último mantenimiento
    2. Última calibración (si no hay mantenimiento)
    3. Fecha de adquisición
    4. NUNCA fecha de registro

    Incluye equipos De Baja/Inactivos del año actual para cumplimiento correcto:
    - Equipo De Baja: actividades desde fecha_baja → No Cumplido; año anterior → excluido
    - Equipo Inactivo: fechas pasadas no realizadas → No Cumplido; fechas futuras → Pendiente

    OPTIMIZACIÓN: Pre-fetch bulk — 3 queries total independiente del número de equipos.
    Elimina el N+1 anterior (1 query por equipo × fecha programada).
    """
    from django.db.models import Max

    equipos = list(equipos_queryset)
    if not equipos:
        return []

    equipo_ids = [e.id for e in equipos]

    # ── Pre-fetch bulk: 3 queries total ──────────────────────────────────
    ultimas_mant = dict(
        Mantenimiento.objects.filter(equipo_id__in=equipo_ids)
        .values('equipo_id')
        .annotate(u=Max('fecha_mantenimiento'))
        .values_list('equipo_id', 'u')
    )
    ultimas_cal = dict(
        Calibracion.objects.filter(equipo_id__in=equipo_ids)
        .values('equipo_id')
        .annotate(u=Max('fecha_calibracion'))
        .values_list('equipo_id', 'u')
    )
    realizados_set = set(
        Mantenimiento.objects.filter(
            equipo_id__in=equipo_ids,
            fecha_mantenimiento__year=year,
        ).values_list('equipo_id', 'fecha_mantenimiento__month')
    )
    # ─────────────────────────────────────────────────────────────────────

    projected_maintenances = []

    for equipo in equipos:
        if not equipo.frecuencia_mantenimiento_meses:
            continue

        plan_start_date = (
            ultimas_mant.get(equipo.id)
            or ultimas_cal.get(equipo.id)
            or equipo.fecha_adquisicion
        )
        if not plan_start_date:
            continue

        freq = int(equipo.frecuencia_mantenimiento_meses)
        if freq <= 0:
            continue

        # --- Determinar restricción por baja ---
        fecha_baja = None

        if equipo.estado == ESTADO_DE_BAJA:
            if hasattr(equipo, 'baja_registro') and equipo.baja_registro:
                fecha_baja = equipo.baja_registro.fecha_baja
                if fecha_baja.year < year:
                    continue
            else:
                continue
        # ----------------------------------------

        current_date = plan_start_date
        while current_date.year < year:
            current_date += relativedelta(months=freq)

        while current_date.year == year:
            realizados = (equipo.id, current_date.month) in realizados_set

            if realizados:
                status = 'Realizado'
            elif fecha_baja and current_date >= fecha_baja:
                status = 'No Cumplido'
            elif current_date < today:
                status = 'No Cumplido'
            else:
                status = 'Pendiente/Programado'

            projected_maintenances.append({
                'equipo': equipo,
                'fecha_programada': current_date,
                'status': status,
                'justificacion': get_justificacion_incumplimiento(equipo, status),
            })

            current_date += relativedelta(months=freq)

    return projected_maintenances


@login_required
@monitor_view
def dashboard(request):
    """
    Dashboard principal con métricas clave y gráficos

    Optimizaciones implementadas:
    - Primera carga: <1s (optimizaciones de queries con prefetch)
    - Stats pre-computadas en Empresa para usuarios con empresa propia
    - Cache del dashboard (5 min, invalidado por signals)

    Esta función ha sido refactorizada para mejor mantenibilidad.
    La lógica compleja se ha dividida en funciones auxiliares.
    """
    user = request.user
    today = date.today()
    current_year = today.year

    # El tablero es por sede: el filtro de grupo (grupo-<id>) daba error 500
    redireccion = redirigir_filtro_grupo(request, 'core:dashboard')
    if redireccion:
        return redireccion

    # Filtrado por empresa para superusuarios (solo empresas activas)
    selected_company_id = get_empresa_id_filtro(request)

    # Cache del dashboard (5 min, invalidado por signals vía versioning)
    # El version_key permite invalidar sin delete_pattern ni cache.clear()
    empresa = get_empresa_activa(request) if not user.is_superuser else None
    _empresa_id_para_version = selected_company_id or (str(empresa.id) if empresa else 'all')
    _version_key = (
        f"dashboard_version_{_empresa_id_para_version}"
        if _empresa_id_para_version != 'all'
        else "dashboard_version_all"
    )
    try:
        _cache_version = cache.get(_version_key, 0)
        # La empresa va en la clave: sin ella, al cambiar de sede se veían los datos de la anterior.
        cache_key = f"dashboard_{user.id}_{_empresa_id_para_version}_v{_cache_version}"
        cached_context = cache.get(cache_key)
    except Exception:
        _cache_version = 0
        cache_key = None
        cached_context = None
    if cached_context:
        return render(request, 'core/dashboard.html', cached_context)

    # list() fuerza evaluación del QuerySet para que sea serializable en cache
    empresas_disponibles = list(Empresa.objects.filter(is_deleted=False).order_by('nombre'))

    # Stats desactualizadas (una señal las marcó) o de otro día: se recalculan
    # aquí UNA vez. El candado evita que varios usuarios recalculen a la vez;
    # quien no lo obtiene usa el cálculo completo (mismos números). Esto también
    # reemplaza el recálculo diario, que no estaba programado en producción.
    if (empresa is not None and not user.is_superuser
            and empresa.stats_fecha_calculo != today):
        lock_key = f"stats_recalc_lock_{empresa.id}"
        try:
            obtuvo_lock = cache.add(lock_key, 1, 120)
        except Exception:
            obtuvo_lock = False
        if obtuvo_lock:
            try:
                empresa.recalcular_stats_dashboard()
            except Exception as e:
                logger.error(f"Error recalculando stats de empresa '{empresa.nombre}': {e}")
            finally:
                try:
                    cache.delete(lock_key)
                except Exception:
                    pass

    # Determinar si podemos usar stats pre-computadas
    usar_stats_cached = (
        empresa is not None
        and not user.is_superuser
        and empresa.stats_fecha_calculo == today
    )

    # Obtener queryset de equipos según permisos
    equipos_queryset = _get_equipos_queryset(user, selected_company_id, empresas_disponibles, request=request)

    # Datos de almacenamiento, límites y plan (siempre se calculan igual)
    storage_data = _get_storage_data(user, selected_company_id, request=request)
    equipment_limits_data = _get_equipment_limits_data(user, selected_company_id, equipos_queryset, request=request)
    plan_info_data = _get_plan_info(user, selected_company_id, request=request)
    latest_corrective_maintenances = _get_latest_corrective_maintenances(user, selected_company_id, request=request)
    prestamos_data = _get_prestamos_data(user, selected_company_id, request=request)

    if usar_stats_cached:
        # ── Path rápido: stats pre-computadas desde la BD ──────────────────────
        estadisticas_equipos = {
            'total_equipos': empresa.stats_total_equipos,
            'equipos_activos': empresa.stats_equipos_activos,
            'equipos_inactivos': empresa.stats_equipos_inactivos,
            'equipos_de_baja': empresa.stats_equipos_de_baja,
        }

        # Conteos de actividades desde campos pre-computados
        actividades_data = {
            'calibraciones_vencidas': empresa.stats_calibraciones_vencidas,
            'calibraciones_proximas': empresa.stats_calibraciones_proximas,
            'mantenimientos_vencidos': empresa.stats_mantenimientos_vencidos,
            'mantenimientos_proximas': empresa.stats_mantenimientos_proximos,
            'comprobaciones_vencidas': empresa.stats_comprobaciones_vencidas,
            'comprobaciones_proximas': empresa.stats_comprobaciones_proximas,
        }

        # Códigos de equipos vencidos — 1 sola query (rápida)
        equipos_para_dashboard = equipos_queryset.exclude(estado__in=['De Baja', 'Inactivo'])
        actividades_data.update(_get_vencidos_codigos(equipos_para_dashboard, today))

        # Datos para gráficos: tortas desde JSON pre-computado + líneas normales
        equipos_para_proyecciones = equipos_queryset
        line_data = _get_line_chart_data(equipos_para_dashboard, equipos_para_proyecciones, today)
        pie_data = _build_pie_data_from_empresa_stats(empresa, equipos_queryset)
        graficos_data = {**line_data, **pie_data}
    else:
        # ── Path normal: cálculo completo (superusuario o stats no inicializados) ──
        equipos_para_dashboard = equipos_queryset.exclude(estado__in=['De Baja', 'Inactivo'])
        equipos_para_proyecciones = equipos_queryset

        estadisticas_equipos = _get_estadisticas_equipos(equipos_queryset)
        actividades_data = _get_actividades_data(equipos_para_dashboard, today)
        graficos_data = _get_graficos_data(
            equipos_queryset, equipos_para_dashboard, equipos_para_proyecciones, current_year, today
        )

    # Generar datos JSON para gráficos
    chart_json_data = _get_chart_json_data(graficos_data)

    # Años cerrados con histórico de cumplimiento (selector junto a Desde/Hasta)
    from ..cumplimiento_anual import anios_disponibles
    empresa_historico = empresa
    if user.is_superuser and selected_company_id and str(selected_company_id).isdigit():
        empresa_historico = Empresa.objects.filter(id=selected_company_id).first()
    anios_historico = anios_disponibles(empresa_historico, today)

    # Construir contexto
    context = {
        'titulo_pagina': 'Panel de Control de Metrología',
        'anios_historico': anios_historico,
        'today': today,
        'is_superuser': user.is_superuser,
        'empresas_disponibles': empresas_disponibles,
        'selected_company_id': selected_company_id,
        'latest_corrective_maintenances': latest_corrective_maintenances,

        # Merge all data dictionaries
        **estadisticas_equipos,
        **storage_data,
        **equipment_limits_data,
        **plan_info_data,
        **actividades_data,
        **graficos_data,
        **chart_json_data,
        **prestamos_data
    }

    # Cache por 5 minutos (invalidado automáticamente por signals)
    if cache_key:
        try:
            cache.set(cache_key, context, 300)
        except Exception:
            pass

    # Onboarding (NO se cachea - es específico por usuario y cambia frecuentemente)
    onboarding_progress = None
    empresa_activa_usuario = get_empresa_activa(request)
    if (empresa_activa_usuario
            and getattr(empresa_activa_usuario, 'es_periodo_prueba', False)):
        try:
            onboarding_progress = user.onboarding_progress
        except Exception:
            pass
    context['onboarding_progress'] = onboarding_progress

    # Setup usuarios (NO se cachea - cambia por acción del usuario)
    # Solo mostrar a ADMINISTRADOR, GERENCIA o superusuario — TECNICO no puede gestionar usuarios
    setup_usuarios = None
    puede_gestionar_setup = user.is_superuser or user.is_administrador() or user.is_gerente()
    if puede_gestionar_setup and empresa_activa_usuario and empresa_activa_usuario.tiene_setup_usuarios_pendiente:
        empresa_obj = empresa_activa_usuario
        setup_usuarios = {
            'configurar_plan': empresa_obj.configurar_usuarios_plan_pendiente,
            'slots': empresa_obj.slots_usuarios_pendientes or {},
            'usuarios_existentes': list(
                empresa_obj.usuarios_empresa
                .filter(is_active=True)
                .values('id', 'username', 'first_name', 'last_name', 'email', 'rol_usuario')
            ) if empresa_obj.configurar_usuarios_plan_pendiente else [],
        }
    context['setup_usuarios'] = setup_usuarios

    return render(request, 'core/dashboard.html', context)


def _get_equipos_queryset(user, selected_company_id, empresas_disponibles, request=None):
    """
    Obtiene el queryset de equipos con optimización de queries mediante prefetch.

    Optimización: Reduce N+1 queries usando select_related y prefetch_related.
    - select_related para ForeignKey (empresa)
    - prefetch_related para relaciones inversas (calibraciones, mantenimientos, comprobaciones)
    - to_attr para acceso directo a datos prefetched

    Si se pasa `request`, la empresa se resuelve vía get_empresa_activa
    (sede-aware); si no, se usa user.empresa (comportamiento histórico).
    """
    from django.db.models import Prefetch

    # Solo equipos de empresas activas (no eliminadas)
    equipos_queryset = Equipo.objects.filter(
        empresa__is_deleted=False
    ).select_related(
        'empresa'  # Evita query adicional al acceder equipo.empresa
    ).prefetch_related(
        # Prefetch calibraciones ordenadas (última primero)
        Prefetch(
            'calibraciones',
            queryset=Calibracion.objects.select_related('proveedor').order_by('-fecha_calibracion'),
            to_attr='calibraciones_prefetched'
        ),
        # Prefetch mantenimientos ordenados (último primero)
        Prefetch(
            'mantenimientos',
            queryset=Mantenimiento.objects.order_by('-fecha_mantenimiento'),
            to_attr='mantenimientos_prefetched'
        ),
        # Prefetch comprobaciones ordenadas (última primero)
        Prefetch(
            'comprobaciones',
            queryset=Comprobacion.objects.order_by('-fecha_comprobacion'),
            to_attr='comprobaciones_prefetched'
        )
    )

    if not user.is_superuser:
        empresa_activa = get_empresa_activa(request) if request is not None else user.empresa
        if empresa_activa and not empresa_activa.is_deleted:
            equipos_queryset = equipos_queryset.filter(empresa=empresa_activa)
            selected_company_id = str(empresa_activa.id)
        else:
            # Si el usuario no tiene empresa o su empresa está eliminada, no ve equipos
            equipos_queryset = Equipo.objects.none()
            empresas_disponibles = Empresa.objects.none()

    if selected_company_id:
        equipos_queryset = equipos_queryset.filter(empresa_id=selected_company_id)

    return equipos_queryset


def _get_estadisticas_equipos(equipos_queryset):
    """Obtiene estadísticas agregadas de equipos"""
    from django.db.models import Count, Case, When, IntegerField, Q
    from ..busqueda_equipos import ESTADOS_FUERA_DE_SERVICIO

    estadisticas = equipos_queryset.aggregate(
        total_equipos=Count('id'),
        # Igual que el listado: activo = todo lo que no está inactivo ni de baja
        equipos_activos=Count('id', filter=~Q(estado__in=ESTADOS_FUERA_DE_SERVICIO)),
        equipos_inactivos=Count(Case(When(estado='Inactivo', then=1), output_field=IntegerField())),
        equipos_de_baja=Count(Case(When(estado='De Baja', then=1), output_field=IntegerField()))
    )

    return estadisticas


def _get_storage_data(user, selected_company_id, request=None):
    """
    Obtiene datos de almacenamiento.

    Si se pasa `request`, la empresa se resuelve vía get_empresa_activa
    (sede-aware); si no, se usa user.empresa (comportamiento histórico).
    """
    storage_data = {
        'storage_usage_mb': 0,
        'storage_limit_mb': 0,
        'storage_percentage': 0,
        'storage_status_class': 'text-gray-700 bg-gray-100',
        'storage_empresa_nombre': 'N/A'
    }

    empresa_objetivo = None
    empresa_activa = get_empresa_activa(request) if request is not None else user.empresa

    if user.is_superuser and selected_company_id:
        try:
            empresa_objetivo = Empresa.objects.get(id=selected_company_id)
        except Empresa.DoesNotExist:
            pass
    elif empresa_activa:
        empresa_objetivo = empresa_activa

    if empresa_objetivo:
        storage_usage_mb = empresa_objetivo.get_total_storage_used_mb()
        storage_limit_mb = empresa_objetivo.limite_almacenamiento_mb

        # Formatear para mostrar en GB cuando sea apropiado
        if storage_usage_mb >= 1000:
            storage_usage_display = f"{storage_usage_mb / 1000:.1f} GB"
        else:
            storage_usage_display = f"{storage_usage_mb} MB"

        if storage_limit_mb >= 1000:
            storage_limit_display = f"{storage_limit_mb / 1000:.1f} GB"
        else:
            storage_limit_display = f"{storage_limit_mb} MB"

        storage_data.update({
            'storage_usage_mb': storage_usage_mb,
            'storage_limit_mb': storage_limit_mb,
            'storage_usage_display': storage_usage_display,
            'storage_limit_display': storage_limit_display,
            'storage_percentage': empresa_objetivo.get_storage_usage_percentage(),
            'storage_status_class': empresa_objetivo.get_storage_status_class(),
            'storage_empresa_nombre': empresa_objetivo.nombre
        })

    return storage_data


def _get_equipment_limits_data(user, selected_company_id, equipos_queryset, request=None):
    """
    Obtiene datos de límites de equipos.

    Si se pasa `request`, la empresa se resuelve vía get_empresa_activa
    (sede-aware); si no, se usa user.empresa (comportamiento histórico).
    """
    limits_data = {
        'equipos_limite': 0,
        'equipos_actuales_count': 0,
        'equipos_disponibles': 0,
        'equipos_limite_percentage': 0,
        'equipos_limite_warning': False,
        'equipos_limite_critical': False
    }

    empresa_objetivo = None
    empresa_activa = get_empresa_activa(request) if request is not None else user.empresa

    if user.is_superuser and selected_company_id:
        try:
            empresa_objetivo = Empresa.objects.get(id=selected_company_id)
        except Empresa.DoesNotExist:
            pass
    elif empresa_activa:
        empresa_objetivo = empresa_activa

    if empresa_objetivo:
        equipos_limite = empresa_objetivo.get_limite_equipos()
        equipos_actuales_count = equipos_queryset.count()

        limits_data.update({
            'equipos_limite': equipos_limite,
            'equipos_actuales_count': equipos_actuales_count
        })

        if equipos_limite != float('inf'):
            equipos_disponibles = max(0, equipos_limite - equipos_actuales_count)
            equipos_limite_percentage = (equipos_actuales_count / equipos_limite) * 100 if equipos_limite > 0 else 0

            limits_data.update({
                'equipos_disponibles': equipos_disponibles,
                'equipos_limite_percentage': equipos_limite_percentage,
                'equipos_limite_warning': equipos_limite_percentage >= 80,
                'equipos_limite_critical': equipos_actuales_count >= equipos_limite
            })

    return limits_data


def _get_actividades_data(equipos_para_dashboard, today):
    """Obtiene datos de actividades vencidas y próximas"""
    from datetime import timedelta
    from django.db.models import Count, Case, When, IntegerField

    fecha_limite_proximas = today + timedelta(days=30)

    # Estadísticas de actividades con una sola consulta agregada
    estadisticas_actividades = equipos_para_dashboard.aggregate(
        calibraciones_vencidas=Count(
            Case(When(
                proxima_calibracion__isnull=False,
                proxima_calibracion__lt=today,
                then=1
            ), output_field=IntegerField())
        ),
        calibraciones_proximas=Count(
            Case(When(
                proxima_calibracion__isnull=False,
                proxima_calibracion__gte=today,
                proxima_calibracion__lte=fecha_limite_proximas,
                then=1
            ), output_field=IntegerField())
        ),
        mantenimientos_vencidos=Count(
            Case(When(
                proximo_mantenimiento__isnull=False,
                proximo_mantenimiento__lt=today,
                then=1
            ), output_field=IntegerField())
        ),
        mantenimientos_proximas=Count(
            Case(When(
                proximo_mantenimiento__isnull=False,
                proximo_mantenimiento__gte=today,
                proximo_mantenimiento__lte=fecha_limite_proximas,
                then=1
            ), output_field=IntegerField())
        ),
        comprobaciones_vencidas=Count(
            Case(When(
                proxima_comprobacion__isnull=False,
                proxima_comprobacion__lt=today,
                then=1
            ), output_field=IntegerField())
        ),
        comprobaciones_proximas=Count(
            Case(When(
                proxima_comprobacion__isnull=False,
                proxima_comprobacion__gte=today,
                proxima_comprobacion__lte=fecha_limite_proximas,
                then=1
            ), output_field=IntegerField())
        )
    )

    # OPTIMIZACIÓN: Códigos de equipos vencidos en 1 query en lugar de 3
    estadisticas_actividades.update(_get_vencidos_codigos(equipos_para_dashboard, today))

    return estadisticas_actividades


def _get_graficos_data(equipos_queryset, equipos_para_dashboard, equipos_para_proyecciones, current_year, today):
    """Obtiene todos los datos para gráficos del dashboard"""

    # Datos para gráficas de línea (12 meses)
    # Realizadas: todos los equipos | Programadas: solo activos
    line_data = _get_line_chart_data(equipos_para_dashboard, equipos_para_proyecciones, today)

    # Datos para gráficas de torta — incluir baja_registro para lógica de baja (evita N+1)
    equipos_con_baja = equipos_queryset.select_related('baja_registro')
    equipos_proyecciones_con_baja = equipos_para_proyecciones.select_related('baja_registro')
    pie_data = _get_pie_chart_data(equipos_con_baja, equipos_proyecciones_con_baja, current_year, today)

    return {**line_data, **pie_data}


def _get_line_chart_data(equipos_activos, equipos_todos, today):
    """
    Obtiene datos para gráficos de línea (programadas vs realizadas)

    equipos_activos: solo equipos activos (para calcular programadas)
    equipos_todos: todos los equipos (para calcular realizadas)
    """

    # Calcular rango de fechas (6 meses antes y después)
    start_date_range = today - relativedelta(months=6)
    start_date_range = start_date_range.replace(day=1)

    # Labels para los meses
    line_chart_labels = []
    for i in range(12):
        target_date = start_date_range + relativedelta(months=i)
        line_chart_labels.append(f"{calendar.month_abbr[target_date.month]}. {target_date.year}")

    # Inicializar arrays de datos
    line_data = {
        'line_chart_labels': line_chart_labels,
        'programmed_calibrations_line_data': [0] * 12,
        'programmed_mantenimientos_line_data': [0] * 12,
        'programmed_comprobaciones_line_data': [0] * 12,
        'realized_calibrations_line_data': [0] * 12,
        'realized_preventive_mantenimientos_line_data': [0] * 12,
        'realized_corrective_mantenimientos_line_data': [0] * 12,
        'realized_other_mantenimientos_line_data': [0] * 12,
        'realized_predictive_mantenimientos_line_data': [0] * 12,
        'realized_inspection_mantenimientos_line_data': [0] * 12,
        'realized_comprobaciones_line_data': [0] * 12,
    }

    # Calcular actividades realizadas (TODOS los equipos - incluso dados de baja)
    _calculate_realized_activities(equipos_todos, start_date_range, line_data)

    # Calcular actividades programadas (SOLO equipos activos)
    _calculate_programmed_activities(equipos_activos, start_date_range, line_data)

    return line_data


def _calculate_realized_activities(equipos_para_dashboard, start_date_range, line_data):
    """Calcula actividades realizadas para gráficos de línea"""

    end_date_range = start_date_range + relativedelta(months=12, days=-1)

    # Calibraciones realizadas
    calibraciones = Calibracion.objects.select_related('equipo').filter(
        equipo__in=equipos_para_dashboard,
        fecha_calibracion__gte=start_date_range,
        fecha_calibracion__lte=end_date_range
    )

    for cal in calibraciones:
        month_index = ((cal.fecha_calibracion.year - start_date_range.year) * 12 +
                      cal.fecha_calibracion.month - start_date_range.month)
        if 0 <= month_index < 12:
            line_data['realized_calibrations_line_data'][month_index] += 1

    # Mantenimientos realizados
    mantenimientos = Mantenimiento.objects.select_related('equipo').filter(
        equipo__in=equipos_para_dashboard,
        fecha_mantenimiento__gte=start_date_range,
        fecha_mantenimiento__lte=end_date_range
    )

    for mant in mantenimientos:
        month_index = ((mant.fecha_mantenimiento.year - start_date_range.year) * 12 +
                      mant.fecha_mantenimiento.month - start_date_range.month)
        if 0 <= month_index < 12:
            if mant.tipo_mantenimiento == 'Preventivo':
                line_data['realized_preventive_mantenimientos_line_data'][month_index] += 1
            elif mant.tipo_mantenimiento == 'Correctivo':
                line_data['realized_corrective_mantenimientos_line_data'][month_index] += 1
            elif mant.tipo_mantenimiento == 'Predictivo':
                line_data['realized_predictive_mantenimientos_line_data'][month_index] += 1
            elif mant.tipo_mantenimiento == 'Inspección':
                line_data['realized_inspection_mantenimientos_line_data'][month_index] += 1
            else:
                line_data['realized_other_mantenimientos_line_data'][month_index] += 1

    # Comprobaciones realizadas
    comprobaciones = Comprobacion.objects.select_related('equipo').filter(
        equipo__in=equipos_para_dashboard,
        fecha_comprobacion__gte=start_date_range,
        fecha_comprobacion__lte=end_date_range
    )

    for comp in comprobaciones:
        month_index = ((comp.fecha_comprobacion.year - start_date_range.year) * 12 +
                      comp.fecha_comprobacion.month - start_date_range.month)
        if 0 <= month_index < 12:
            line_data['realized_comprobaciones_line_data'][month_index] += 1


def _calculate_programmed_activities(equipos_para_dashboard, start_date_range, line_data):
    """
    Calcula actividades programadas para gráficos de línea usando datos prefetched.

    OPTIMIZACIÓN: Usa datos prefetched para evitar N+1 queries.
    En lugar de equipo.calibraciones.order_by().first() (QUERY),
    usa getattr(equipo, 'calibraciones_prefetched', [])[0] (SIN QUERY).

    Jerarquía de fechas:
    1. Última actividad del tipo específico
    2. Última calibración (si no hay actividad del tipo)
    3. Fecha de adquisición
    4. NUNCA fecha de registro
    """

    for equipo in equipos_para_dashboard:
        # Calcular calibraciones programadas
        if equipo.frecuencia_calibracion_meses and equipo.frecuencia_calibracion_meses > 0:
            try:
                freq_months = int(equipo.frecuencia_calibracion_meses)
                if freq_months > 0:
                    # OPTIMIZACIÓN: Usar datos prefetched en lugar de query
                    calibraciones_list = getattr(equipo, 'calibraciones_prefetched', [])
                    latest_calibracion = calibraciones_list[0] if calibraciones_list else None

                    if latest_calibracion:
                        start_date_cal = latest_calibracion.fecha_calibracion
                    elif equipo.fecha_adquisicion:
                        start_date_cal = equipo.fecha_adquisicion
                    else:
                        continue  # Sin fecha válida, saltar

                    _add_programmed_activity_to_chart(
                        start_date_cal, freq_months,
                        start_date_range, line_data['programmed_calibrations_line_data']
                    )
            except (ValueError, TypeError):
                pass

        # Calcular mantenimientos programados
        if equipo.frecuencia_mantenimiento_meses and equipo.frecuencia_mantenimiento_meses > 0:
            try:
                freq_months = int(equipo.frecuencia_mantenimiento_meses)
                if freq_months > 0:
                    # OPTIMIZACIÓN: Usar datos prefetched en lugar de queries
                    mantenimientos_list = getattr(equipo, 'mantenimientos_prefetched', [])
                    latest_mantenimiento = mantenimientos_list[0] if mantenimientos_list else None

                    if latest_mantenimiento:
                        start_date_mant = latest_mantenimiento.fecha_mantenimiento
                    else:
                        # Jerarquía: usar última calibración si no hay mantenimiento
                        calibraciones_list = getattr(equipo, 'calibraciones_prefetched', [])
                        latest_calibracion = calibraciones_list[0] if calibraciones_list else None
                        if latest_calibracion:
                            start_date_mant = latest_calibracion.fecha_calibracion
                        elif equipo.fecha_adquisicion:
                            start_date_mant = equipo.fecha_adquisicion
                        else:
                            continue  # Sin fecha válida, saltar

                    _add_programmed_activity_to_chart(
                        start_date_mant, freq_months,
                        start_date_range, line_data['programmed_mantenimientos_line_data']
                    )
            except (ValueError, TypeError):
                pass

        # Calcular comprobaciones programadas
        if equipo.frecuencia_comprobacion_meses and equipo.frecuencia_comprobacion_meses > 0:
            try:
                freq_months = int(equipo.frecuencia_comprobacion_meses)
                if freq_months > 0:
                    # OPTIMIZACIÓN: Usar datos prefetched en lugar de queries
                    comprobaciones_list = getattr(equipo, 'comprobaciones_prefetched', [])
                    latest_comprobacion = comprobaciones_list[0] if comprobaciones_list else None

                    if latest_comprobacion:
                        start_date_comp = latest_comprobacion.fecha_comprobacion
                    else:
                        # Jerarquía: usar última calibración si no hay comprobación
                        calibraciones_list = getattr(equipo, 'calibraciones_prefetched', [])
                        latest_calibracion = calibraciones_list[0] if calibraciones_list else None
                        if latest_calibracion:
                            start_date_comp = latest_calibracion.fecha_calibracion
                        elif equipo.fecha_adquisicion:
                            start_date_comp = equipo.fecha_adquisicion
                        else:
                            continue  # Sin fecha válida, saltar

                    _add_programmed_activity_to_chart(
                        start_date_comp, freq_months,
                        start_date_range, line_data['programmed_comprobaciones_line_data']
                    )
            except (ValueError, TypeError):
                pass


def _add_programmed_activity_to_chart(plan_start_date, freq_months, start_date_range, data_array):
    """Añade actividades programadas al array de datos del gráfico"""

    # Validar freq_months para evitar división por cero
    if freq_months <= 0:
        return

    # Calcular primera fecha de actividad en el rango
    diff_months = ((start_date_range.year - plan_start_date.year) * 12 +
                   start_date_range.month - plan_start_date.month)
    num_intervals = max(0, (diff_months + freq_months - 1) // freq_months)

    current_plan_date = plan_start_date + relativedelta(months=num_intervals * freq_months)
    end_date = start_date_range + relativedelta(months=12)

    # Añadir fechas programadas al array
    max_iterations = 12 + freq_months  # Límite de seguridad
    iteration = 0

    while (current_plan_date < end_date and iteration < max_iterations):
        if start_date_range <= current_plan_date < end_date:
            month_index = ((current_plan_date.year - start_date_range.year) * 12 +
                          current_plan_date.month - start_date_range.month)
            if 0 <= month_index < 12:
                data_array[month_index] += 1

        try:
            current_plan_date += relativedelta(months=freq_months)
        except OverflowError:
            break

        iteration += 1


def _get_pie_chart_data(equipos_queryset, equipos_para_dashboard, current_year, today):
    """Obtiene datos para gráficos de torta"""
    from collections import defaultdict

    pie_data = {}

    # Estados de equipos
    estado_equipos_counts = defaultdict(int)
    for equipo in equipos_queryset.all():
        estado_equipos_counts[equipo.estado] += 1

    pie_data.update({
        'estado_equipos_labels': list(estado_equipos_counts.keys()),
        'estado_equipos_data': list(estado_equipos_counts.values())
    })

    # Calibraciones (cumplimiento anual) - Solo equipos activos
    projected_calibraciones = get_projected_activities_for_year(equipos_para_dashboard, 'calibracion', current_year, today)
    cal_data = _process_projected_activities_for_pie(projected_calibraciones, 'cal')
    pie_data.update(cal_data)

    # Comprobaciones (cumplimiento anual) - Solo equipos activos
    projected_comprobaciones = get_projected_activities_for_year(equipos_para_dashboard, 'comprobacion', current_year, today)
    comp_data = _process_projected_activities_for_pie(projected_comprobaciones, 'comp')
    pie_data.update(comp_data)

    # Mantenimientos (cumplimiento anual) - Solo equipos activos
    projected_mantenimientos = get_projected_maintenance_compliance_for_year(equipos_para_dashboard, current_year, today)
    mant_data = _process_projected_activities_for_pie(projected_mantenimientos, 'mant')
    pie_data.update(mant_data)

    # Mantenimientos por tipo
    mantenimientos_tipo_counts = defaultdict(int)
    for mant in Mantenimiento.objects.filter(equipo__in=equipos_para_dashboard):
        mantenimientos_tipo_counts[mant.tipo_mantenimiento] += 1

    pie_data.update({
        'mantenimientos_tipo_labels': list(mantenimientos_tipo_counts.keys()),
        'mantenimientos_tipo_data': list(mantenimientos_tipo_counts.values()),
        'pie_chart_colors_mant_types': ['#ffc107', '#dc3545', '#17a2b8', '#6c757d', '#8672cb']
    })

    return pie_data


def _get_chart_json_data(graficos_data):
    """Genera datos JSON para los gráficos del dashboard"""
    chart_json_data = {}

    # Datos para gráficos de torta de calibraciones
    cal_labels = ['Realizadas', 'No Cumplidas', 'Pendientes/Programadas']
    cal_data = [
        graficos_data.get('cal_realized_anual', 0),
        graficos_data.get('cal_no_cumplido_anual', 0),
        graficos_data.get('cal_pendiente_anual', 0)
    ]
    cal_colors = ['#28a745', '#dc3545', '#ffc107']  # Verde, Rojo, Amarillo

    chart_json_data.update({
        'calibraciones_torta_labels_json': json.dumps(cal_labels),
        'calibraciones_torta_data_json': json.dumps(cal_data),
        'pie_chart_colors_cal_json': json.dumps(cal_colors)
    })

    # Datos para gráficos de torta de mantenimientos (cumplimiento)
    mant_labels = ['Realizados', 'No Cumplidos', 'Pendientes/Programados']
    mant_data = [
        graficos_data.get('mant_realized_anual', 0),
        graficos_data.get('mant_no_cumplido_anual', 0),
        graficos_data.get('mant_pendiente_anual', 0)
    ]
    mant_colors = ['#28a745', '#dc3545', '#ffc107']

    chart_json_data.update({
        'mantenimientos_cumplimiento_torta_labels_json': json.dumps(mant_labels),
        'mantenimientos_cumplimiento_torta_data_json': json.dumps(mant_data),
        'pie_chart_colors_mant_compliance_json': json.dumps(mant_colors)
    })

    # Datos para gráficos de torta de mantenimientos por tipo
    mant_tipo_labels = graficos_data.get('mantenimientos_tipo_labels', [])
    mant_tipo_data = graficos_data.get('mantenimientos_tipo_data', [])
    mant_tipo_colors = graficos_data.get('pie_chart_colors_mant_types', ['#ffc107', '#dc3545', '#17a2b8', '#6c757d', '#8672cb'])

    chart_json_data.update({
        'mantenimientos_tipo_labels_json': json.dumps(mant_tipo_labels),
        'mantenimientos_tipo_data_json': json.dumps(mant_tipo_data),
        'pie_chart_colors_mant_types_json': json.dumps(mant_tipo_colors)
    })

    # Datos para gráficos de torta de comprobaciones
    comp_labels = ['Realizadas', 'No Cumplidas', 'Pendientes/Programadas']
    comp_data = [
        graficos_data.get('comp_realized_anual', 0),
        graficos_data.get('comp_no_cumplido_anual', 0),
        graficos_data.get('comp_pendiente_anual', 0)
    ]
    comp_colors = ['#28a745', '#dc3545', '#ffc107']

    chart_json_data.update({
        'comprobaciones_torta_labels_json': json.dumps(comp_labels),
        'comprobaciones_torta_data_json': json.dumps(comp_data),
        'pie_chart_colors_comp_json': json.dumps(comp_colors)
    })

    # Datos para gráficos de línea
    chart_json_data.update({
        'line_chart_labels_json': json.dumps(graficos_data.get('line_chart_labels', [])),
        'programmed_calibrations_line_data_json': json.dumps(graficos_data.get('programmed_calibrations_line_data', [])),
        'realized_calibrations_line_data_json': json.dumps(graficos_data.get('realized_calibrations_line_data', [])),
        'programmed_mantenimientos_line_data_json': json.dumps(graficos_data.get('programmed_mantenimientos_line_data', [])),
        'realized_preventive_mantenimientos_line_data_json': json.dumps(graficos_data.get('realized_preventive_mantenimientos_line_data', [])),
        'realized_corrective_mantenimientos_line_data_json': json.dumps(graficos_data.get('realized_corrective_mantenimientos_line_data', [])),
        'realized_other_mantenimientos_line_data_json': json.dumps(graficos_data.get('realized_other_mantenimientos_line_data', [])),
        'realized_predictive_mantenimientos_line_data_json': json.dumps(graficos_data.get('realized_predictive_mantenimientos_line_data', [])),
        'realized_inspection_mantenimientos_line_data_json': json.dumps(graficos_data.get('realized_inspection_mantenimientos_line_data', [])),
        'programmed_comprobaciones_line_data_json': json.dumps(graficos_data.get('programmed_comprobaciones_line_data', [])),
        'realized_comprobaciones_line_data_json': json.dumps(graficos_data.get('realized_comprobaciones_line_data', []))
    })

    return chart_json_data


def _process_projected_activities_for_pie(projected_activities, prefix):
    """Procesa actividades proyectadas para gráficos de torta"""

    total_programmed = len(projected_activities)
    realized = sum(1 for act in projected_activities if act['status'] == 'Realizado')
    no_cumplido = sum(1 for act in projected_activities if act['status'] == 'No Cumplido')
    pendiente = sum(1 for act in projected_activities if act['status'] == 'Pendiente/Programado')

    if total_programmed == 0:
        return {
            f'{prefix}_total_programmed_anual': 0,
            f'{prefix}_realized_anual': 0,
            f'{prefix}_no_cumplido_anual': 0,
            f'{prefix}_pendiente_anual': 0,
            f'{prefix}_realized_anual_percent': 0,
            f'{prefix}_no_cumplido_anual_percent': 0,
            f'{prefix}_pendiente_anual_percent': 0,
        }

    return {
        f'{prefix}_total_programmed_anual': total_programmed,
        f'{prefix}_realized_anual': realized,
        f'{prefix}_no_cumplido_anual': no_cumplido,
        f'{prefix}_pendiente_anual': pendiente,
        f'{prefix}_realized_anual_percent': round((realized / total_programmed) * 100),
        f'{prefix}_no_cumplido_anual_percent': round((no_cumplido / total_programmed) * 100),
        f'{prefix}_pendiente_anual_percent': round((pendiente / total_programmed) * 100),
    }


def _get_vencidos_codigos(equipos_para_dashboard, today):
    """
    Obtiene los códigos internos de equipos con actividades vencidas.
    1 sola query — se usa tanto en el path normal como en el path de stats cached.
    """
    equipos_vencidos = equipos_para_dashboard.filter(
        Q(proxima_calibracion__lt=today) |
        Q(proximo_mantenimiento__lt=today) |
        Q(proxima_comprobacion__lt=today)
    ).values_list('codigo_interno', 'proxima_calibracion', 'proximo_mantenimiento', 'proxima_comprobacion')

    vencidos_calibracion_codigos = []
    vencidos_mantenimiento_codigos = []
    vencidos_comprobacion_codigos = []

    for codigo, prox_cal, prox_mant, prox_comp in equipos_vencidos:
        if prox_cal and prox_cal < today:
            vencidos_calibracion_codigos.append(codigo)
        if prox_mant and prox_mant < today:
            vencidos_mantenimiento_codigos.append(codigo)
        if prox_comp and prox_comp < today:
            vencidos_comprobacion_codigos.append(codigo)

    return {
        'vencidos_calibracion_codigos': vencidos_calibracion_codigos,
        'vencidos_mantenimiento_codigos': vencidos_mantenimiento_codigos,
        'vencidos_comprobacion_codigos': vencidos_comprobacion_codigos,
    }


def _build_pie_data_from_empresa_stats(empresa, equipos_queryset):
    """
    Construye datos para gráficos de torta usando stats pre-computadas de Empresa.
    Retorna el mismo formato que _get_pie_chart_data().
    """
    from collections import defaultdict

    def _expand(data, prefix):
        r = data.get('realizadas', 0) if data else 0
        n = data.get('no_cumplidas', 0) if data else 0
        p = data.get('pendientes', 0) if data else 0
        total = r + n + p
        if total == 0:
            return {
                f'{prefix}_total_programmed_anual': 0,
                f'{prefix}_realized_anual': 0,
                f'{prefix}_no_cumplido_anual': 0,
                f'{prefix}_pendiente_anual': 0,
                f'{prefix}_realized_anual_percent': 0,
                f'{prefix}_no_cumplido_anual_percent': 0,
                f'{prefix}_pendiente_anual_percent': 0,
            }
        return {
            f'{prefix}_total_programmed_anual': total,
            f'{prefix}_realized_anual': r,
            f'{prefix}_no_cumplido_anual': n,
            f'{prefix}_pendiente_anual': p,
            f'{prefix}_realized_anual_percent': round((r / total) * 100),
            f'{prefix}_no_cumplido_anual_percent': round((n / total) * 100),
            f'{prefix}_pendiente_anual_percent': round((p / total) * 100),
        }

    pie_data = {}

    # Estados de equipos desde campos pre-computados
    pie_data.update({
        'estado_equipos_labels': ['Activo', 'Inactivo', 'De Baja'],
        'estado_equipos_data': [
            empresa.stats_equipos_activos,
            empresa.stats_equipos_inactivos,
            empresa.stats_equipos_de_baja,
        ],
    })

    # Cumplimiento anual desde JSON pre-computado
    pie_data.update(_expand(empresa.stats_compliance_calibracion, 'cal'))
    pie_data.update(_expand(empresa.stats_compliance_comprobacion, 'comp'))
    pie_data.update(_expand(empresa.stats_compliance_mantenimiento, 'mant'))

    # Mantenimientos por tipo — 1 query rápida
    mantenimientos_tipo_counts = defaultdict(int)
    for mant in Mantenimiento.objects.filter(equipo__in=equipos_queryset):
        mantenimientos_tipo_counts[mant.tipo_mantenimiento] += 1

    pie_data.update({
        'mantenimientos_tipo_labels': list(mantenimientos_tipo_counts.keys()),
        'mantenimientos_tipo_data': list(mantenimientos_tipo_counts.values()),
        'pie_chart_colors_mant_types': ['#ffc107', '#dc3545', '#17a2b8', '#6c757d', '#8672cb'],
    })

    return pie_data


def _get_latest_corrective_maintenances(user, selected_company_id, request=None):
    """
    Obtiene los mantenimientos correctivos más recientes.

    Si se pasa `request`, la empresa se resuelve vía get_empresa_activa
    (sede-aware); si no, se usa user.empresa (comportamiento histórico).
    """

    query = Mantenimiento.objects.filter(tipo_mantenimiento='Correctivo').order_by('-fecha_mantenimiento')

    if not user.is_superuser:
        empresa_activa = get_empresa_activa(request) if request is not None else user.empresa
        if empresa_activa:
            query = query.filter(equipo__empresa=empresa_activa)
        else:
            query = Mantenimiento.objects.none()
    elif selected_company_id:
        query = query.filter(equipo__empresa_id=selected_company_id)

    return list(query[:5])  # Últimos 5 (list() para serialización en cache)


def _get_plan_info(user, selected_company_id, request=None):
    """
    Obtiene información del plan de la empresa.

    Si se pasa `request`, la empresa se resuelve vía get_empresa_activa
    (sede-aware); si no, se usa user.empresa (comportamiento histórico).
    """
    empresa = None

    if not user.is_superuser:
        empresa = get_empresa_activa(request) if request is not None else user.empresa
    elif selected_company_id:
        try:
            empresa = Empresa.objects.get(id=selected_company_id)
        except Empresa.DoesNotExist:
            empresa = None

    if not empresa:
        return {'plan_info': None}

    plan_actual = empresa.get_plan_actual()
    dias_restantes = empresa.get_dias_restantes_plan()

    # Convertir almacenamiento a formato legible
    almacenamiento_mb = empresa.get_limite_almacenamiento()
    limite_equipos = empresa.get_limite_equipos()

    # acceso_manual_activo devuelve float('inf') — proteger filesizeformat y otros filtros
    if almacenamiento_mb == float('inf'):
        almacenamiento_mb = None
        almacenamiento_display = 'Ilimitado'
    elif almacenamiento_mb >= 1000:
        almacenamiento_display = f"{almacenamiento_mb / 1000:.1f} GB".replace(".0", "")
    else:
        almacenamiento_display = f"{almacenamiento_mb} MB"

    if limite_equipos == float('inf'):
        limite_equipos = None

    # Detectar si es un trial expirado (diferente de plan gratuito real)
    es_trial_expirado = (
        empresa.es_periodo_prueba
        and empresa.get_estado_suscripcion_display() == "Período de Prueba Expirado"
    )

    plan_info = {
        'plan_actual': plan_actual,
        'limite_equipos_actual': limite_equipos,
        'limite_almacenamiento_actual': almacenamiento_mb,
        'limite_almacenamiento_display': almacenamiento_display,
        'dias_restantes': dias_restantes if dias_restantes != float('inf') else 'inf',
        'es_trial_expirado': es_trial_expirado,
    }

    return {'plan_info': plan_info}


def _get_prestamos_data(user, selected_company_id, request=None):
    """
    Obtiene datos de préstamos de equipos (NUEVO - NO modifica lógica existente)

    Esta función es completamente independiente y solo agrega nuevas estadísticas
    al dashboard sin afectar ninguna funcionalidad existente.

    Si se pasa `request`, la empresa se resuelve vía get_empresa_activa
    (sede-aware); si no, se usa user.empresa (comportamiento histórico).
    """
    from core.models import PrestamoEquipo
    from datetime import timedelta

    # Filtrar préstamos según permisos del usuario
    prestamos_queryset = PrestamoEquipo.objects.select_related('equipo', 'empresa')

    if not user.is_superuser:
        empresa_activa = get_empresa_activa(request) if request is not None else user.empresa
        if empresa_activa:
            prestamos_queryset = prestamos_queryset.filter(empresa=empresa_activa)
        else:
            prestamos_queryset = PrestamoEquipo.objects.none()
    elif selected_company_id:
        prestamos_queryset = prestamos_queryset.filter(empresa_id=selected_company_id)

    # Estadísticas de préstamos
    prestamos_activos = prestamos_queryset.filter(
        estado_prestamo=PRESTAMO_ACTIVO,
        fecha_devolucion_real__isnull=True
    )

    total_prestamos_activos = prestamos_activos.count()

    # Préstamos vencidos
    today = date.today()
    prestamos_vencidos_count = prestamos_activos.filter(
        fecha_devolucion_programada__isnull=False,
        fecha_devolucion_programada__lt=today
    ).count()

    # Devoluciones próximas (próximos 7 días)
    fecha_limite_proximas = today + timedelta(days=7)
    devoluciones_proximas_count = prestamos_activos.filter(
        fecha_devolucion_programada__isnull=False,
        fecha_devolucion_programada__gte=today,
        fecha_devolucion_programada__lte=fecha_limite_proximas
    ).count()

    return {
        'total_prestamos_activos': total_prestamos_activos,
        'prestamos_vencidos_count': prestamos_vencidos_count,
        'devoluciones_proximas_count': devoluciones_proximas_count,
    }


@login_required
@monitor_view
def get_chart_details(request):
    """
    API endpoint para obtener detalles de equipos en gráficas

    Parámetros:
    - chart_type: 'pie' o 'line'
    - activity_type: 'calibracion', 'mantenimiento', 'comprobacion'
    - status: 'Realizado', 'No Cumplido', 'Pendiente/Programado' (para pie)
    - month_index: 0-11 (para line)
    - data_type: 'programmed' o 'realized' (para line)
    """
    user = request.user
    today = date.today()
    current_year = today.year

    chart_type = request.GET.get('chart_type')
    activity_type = request.GET.get('activity_type')
    status_filter = request.GET.get('status')
    month_index = request.GET.get('month_index')
    data_type = request.GET.get('data_type')  # 'programmed' o 'realized'

    # Filtrado por empresa
    selected_company_id = get_empresa_id_filtro(request)
    empresas_disponibles = Empresa.objects.filter(is_deleted=False)
    equipos_queryset = _get_equipos_queryset(user, selected_company_id, empresas_disponibles, request=request)

    # Para proyecciones anuales (tortas): incluir TODOS los equipos
    # Optimización: Prefetch del registro de baja para evitar N+1 queries
    equipos_para_proyecciones = equipos_queryset.select_related('baja_registro')

    # Para actividades programadas en líneas: solo equipos activos
    equipos_activos = equipos_queryset.exclude(estado__in=['De Baja', 'Inactivo'])

    result = []

    anio_param = request.GET.get('anio')
    if chart_type == 'pie' and anio_param:
        foto, error = _foto_cumplimiento_de_request(request, anio_param)
        if error:
            return error
        if activity_type not in ('calibracion', 'mantenimiento', 'comprobacion'):
            return JsonResponse({'error': 'Tipo de actividad inválido'}, status=400)
        from ..cumplimiento_anual import detalle
        status_map = {
            'Realizadas': 'Realizado', 'Realizados': 'Realizado',
            'No Cumplidas': 'No Cumplido', 'No Cumplidos': 'No Cumplido',
            'Pendientes/Programadas': 'Pendiente/Programado',
            'Pendientes/Programados': 'Pendiente/Programado',
        }
        status = None
        if status_filter and status_filter.lower() != 'all' and status_filter != 'Todas':
            status = status_map.get(status_filter, status_filter)
        filas = detalle(foto, activity_type, status)
        return JsonResponse({'success': True, 'data': filas, 'count': len(filas), 'anio': foto.anio})

    if chart_type == 'pie':
        # Obtener actividades proyectadas del año (TODOS los equipos)
        if activity_type == 'calibracion':
            projected_activities = get_projected_activities_for_year(equipos_para_proyecciones, 'calibracion', current_year, today)
        elif activity_type == 'mantenimiento':
            projected_activities = get_projected_maintenance_compliance_for_year(equipos_para_proyecciones, current_year, today)
        elif activity_type == 'comprobacion':
            projected_activities = get_projected_activities_for_year(equipos_para_proyecciones, 'comprobacion', current_year, today)
        else:
            return JsonResponse({'error': 'Tipo de actividad inválido'}, status=400)

        # DEBUG: Log de actividades proyectadas
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"=== API CHART DETAILS DEBUG ===")
        logger.info(f"Activity type: {activity_type}")
        logger.info(f"Current year: {current_year}")
        logger.info(f"Today: {today}")
        logger.info(f"Equipos queryset count: {equipos_queryset.count()}")
        logger.info(f"Equipos para proyecciones count: {equipos_para_proyecciones.count()}")
        logger.info(f"Total projected activities: {len(projected_activities)}")
        logger.info(f"Status filter received: {status_filter}")

        # Contar por status y mostrar detalle
        status_counts = {}
        for act in projected_activities:
            status = act['status']
            status_counts[status] = status_counts.get(status, 0) + 1
            logger.info(f"  - {act['equipo'].codigo_interno}: {act['fecha_programada']} -> {status}")
        logger.info(f"Status distribution: {status_counts}")

        # Normalizar el status_filter para manejar plural/singular
        # Los labels de las gráficas están en plural pero los estados en singular
        status_map = {
            'Realizadas': 'Realizado',
            'No Cumplidas': 'No Cumplido',
            'Pendientes/Programadas': 'Pendiente/Programado',
            'Realizados': 'Realizado',
            'No Cumplidos': 'No Cumplido',
            'Pendientes/Programados': 'Pendiente/Programado'
        }

        # Inicializar normalized_status
        normalized_status = None

        # Si no hay status_filter o es "all", devolver todas
        if not status_filter or status_filter.lower() == 'all' or status_filter == 'Todas':
            filtered = projected_activities
            logger.info(f"Returning all activities: {len(filtered)}")
        else:
            normalized_status = status_map.get(status_filter, status_filter)
            logger.info(f"Normalized status: {normalized_status}")

            # Filtrar por estado
            filtered = [act for act in projected_activities if act['status'] == normalized_status]
            logger.info(f"Filtered activities count: {len(filtered)}")

        # Formatear para respuesta
        for act in filtered:
            justificacion = get_justificacion_incumplimiento(act['equipo'], act['status'])
            result.append({
                'codigo': act['equipo'].codigo_interno,
                'nombre': act['equipo'].nombre,
                'estado_equipo': act['equipo'].estado,
                'fecha_programada': act['fecha_programada'].strftime('%d/%m/%Y'),
                'status': act['status'],
                'justificacion': justificacion
            })

    elif chart_type == 'line':
        # Calcular rango de fechas (6 meses antes y después)
        start_date_range = today - relativedelta(months=6)
        start_date_range = start_date_range.replace(day=1)

        try:
            month_idx = int(month_index)
            target_month_date = start_date_range + relativedelta(months=month_idx)
            target_year = target_month_date.year
            target_month = target_month_date.month
        except (ValueError, TypeError):
            return JsonResponse({'error': 'Índice de mes inválido'}, status=400)

        if data_type == 'programmed':
            # Obtener equipos con actividades programadas en ese mes (SOLO equipos activos)
            for equipo in equipos_activos:
                if activity_type == 'calibracion' and equipo.frecuencia_calibracion_meses:
                    latest_cal = equipo.calibraciones.order_by('-fecha_calibracion').first()
                    start_date = latest_cal.fecha_calibracion if latest_cal else equipo.fecha_adquisicion
                    freq = int(equipo.frecuencia_calibracion_meses)
                elif activity_type == 'mantenimiento' and equipo.frecuencia_mantenimiento_meses:
                    latest_mant = equipo.mantenimientos.order_by('-fecha_mantenimiento').first()
                    if latest_mant:
                        start_date = latest_mant.fecha_mantenimiento
                    else:
                        latest_cal = equipo.calibraciones.order_by('-fecha_calibracion').first()
                        start_date = latest_cal.fecha_calibracion if latest_cal else equipo.fecha_adquisicion
                    freq = int(equipo.frecuencia_mantenimiento_meses)
                elif activity_type == 'comprobacion' and equipo.frecuencia_comprobacion_meses:
                    latest_comp = equipo.comprobaciones.order_by('-fecha_comprobacion').first()
                    if latest_comp:
                        start_date = latest_comp.fecha_comprobacion
                    else:
                        latest_cal = equipo.calibraciones.order_by('-fecha_calibracion').first()
                        start_date = latest_cal.fecha_calibracion if latest_cal else equipo.fecha_adquisicion
                    freq = int(equipo.frecuencia_comprobacion_meses)
                else:
                    continue

                if not start_date or freq <= 0:
                    continue

                # Calcular si este equipo tiene actividad programada en el mes objetivo
                current_date = start_date
                while current_date.year < target_year or (current_date.year == target_year and current_date.month < target_month):
                    current_date += relativedelta(months=freq)

                if current_date.year == target_year and current_date.month == target_month:
                    result.append({
                        'codigo': equipo.codigo_interno,
                        'nombre': equipo.nombre,
                        'estado_equipo': equipo.estado,
                        'fecha_programada': current_date.strftime('%d/%m/%Y'),
                        'status': 'Programada'
                    })

        elif data_type == 'realized':
            # Obtener actividades realizadas en ese mes (TODOS los equipos)
            if activity_type == 'calibracion':
                actividades = Calibracion.objects.filter(
                    equipo__in=equipos_para_proyecciones,
                    fecha_calibracion__year=target_year,
                    fecha_calibracion__month=target_month
                ).select_related('equipo', 'equipo__empresa')

                for act in actividades:
                    result.append({
                        'codigo': act.equipo.codigo_interno,
                        'nombre': act.equipo.nombre,
                        'estado_equipo': act.equipo.estado,
                        'fecha_realizada': act.fecha_calibracion.strftime('%d/%m/%Y'),
                        'status': 'Realizada'
                    })

            elif activity_type == 'mantenimiento':
                actividades = Mantenimiento.objects.filter(
                    equipo__in=equipos_para_proyecciones,
                    fecha_mantenimiento__year=target_year,
                    fecha_mantenimiento__month=target_month
                ).select_related('equipo', 'equipo__empresa')

                for act in actividades:
                    result.append({
                        'codigo': act.equipo.codigo_interno,
                        'nombre': act.equipo.nombre,
                        'estado_equipo': act.equipo.estado,
                        'fecha_realizada': act.fecha_mantenimiento.strftime('%d/%m/%Y'),
                        'tipo': act.tipo_mantenimiento,
                        'status': 'Realizada'
                    })

            elif activity_type == 'comprobacion':
                actividades = Comprobacion.objects.filter(
                    equipo__in=equipos_para_proyecciones,
                    fecha_comprobacion__year=target_year,
                    fecha_comprobacion__month=target_month
                ).select_related('equipo', 'equipo__empresa')

                for act in actividades:
                    result.append({
                        'codigo': act.equipo.codigo_interno,
                        'nombre': act.equipo.nombre,
                        'estado_equipo': act.equipo.estado,
                        'fecha_realizada': act.fecha_comprobacion.strftime('%d/%m/%Y'),
                        'status': 'Realizada'
                    })

    else:
        return JsonResponse({'error': 'Tipo de gráfica inválido'}, status=400)

    # Información de debug
    debug_info = {
        'chart_type': chart_type,
        'activity_type': activity_type,
        'status_filter': status_filter if chart_type == 'pie' else None,
        'data_type': data_type if chart_type == 'line' else None,
        'equipos_queryset_count': equipos_queryset.count(),
        'equipos_para_proyecciones_count': equipos_para_proyecciones.count(),
        'equipos_activos_count': equipos_activos.count()
    }

    if chart_type == 'pie':
        debug_info['total_projected'] = len(projected_activities)
        debug_info['status_distribution'] = status_counts
        debug_info['normalized_status'] = normalized_status
        debug_info['filtered_count'] = len(filtered)

    return JsonResponse({
        'success': True,
        'data': result,
        'count': len(result),
        'debug': debug_info
    })


def get_projected_activities_for_range(equipos_queryset, activity_type, start_date, end_date, today):
    """
    Actividades proyectadas entre start_date y end_date (inclusivo).
    Misma lógica que get_projected_activities_for_year pero para un rango arbitrario.
    """
    from django.db.models import Max

    equipos = list(equipos_queryset)
    if not equipos:
        return []

    equipo_ids = [e.id for e in equipos]

    if activity_type == 'calibracion':
        ultimas = dict(
            Calibracion.objects.filter(equipo_id__in=equipo_ids)
            .values('equipo_id')
            .annotate(u=Max('fecha_calibracion'))
            .values_list('equipo_id', 'u')
        )
        realizadas_set = set(
            Calibracion.objects.filter(
                equipo_id__in=equipo_ids,
                fecha_calibracion__gte=start_date,
                fecha_calibracion__lte=end_date,
            ).values_list('equipo_id', 'fecha_calibracion__year', 'fecha_calibracion__month')
        )
    elif activity_type == 'comprobacion':
        ultimas = dict(
            Comprobacion.objects.filter(equipo_id__in=equipo_ids)
            .values('equipo_id')
            .annotate(u=Max('fecha_comprobacion'))
            .values_list('equipo_id', 'u')
        )
        ultimas_cal = dict(
            Calibracion.objects.filter(equipo_id__in=equipo_ids)
            .values('equipo_id')
            .annotate(u=Max('fecha_calibracion'))
            .values_list('equipo_id', 'u')
        )
        realizadas_set = set(
            Comprobacion.objects.filter(
                equipo_id__in=equipo_ids,
                fecha_comprobacion__gte=start_date,
                fecha_comprobacion__lte=end_date,
            ).values_list('equipo_id', 'fecha_comprobacion__year', 'fecha_comprobacion__month')
        )
    else:
        return []

    projected_activities = []

    for equipo in equipos:
        if activity_type == 'calibracion':
            if not equipo.frecuencia_calibracion_meses:
                continue
            freq = int(equipo.frecuencia_calibracion_meses)
            plan_start_date = ultimas.get(equipo.id) or equipo.fecha_adquisicion
            if not plan_start_date:
                continue
        else:
            if not equipo.frecuencia_comprobacion_meses:
                continue
            freq = int(equipo.frecuencia_comprobacion_meses)
            plan_start_date = (
                ultimas.get(equipo.id)
                or ultimas_cal.get(equipo.id)
                or equipo.fecha_adquisicion
            )
            if not plan_start_date:
                continue

        if freq <= 0:
            continue

        fecha_baja = None
        if equipo.estado == ESTADO_DE_BAJA:
            if hasattr(equipo, 'baja_registro') and equipo.baja_registro:
                fecha_baja = equipo.baja_registro.fecha_baja
                if fecha_baja < start_date:
                    continue
            else:
                continue

        current_date = plan_start_date
        while current_date < start_date:
            current_date += relativedelta(months=freq)

        while current_date <= end_date:
            realizadas = (equipo.id, current_date.year, current_date.month) in realizadas_set

            if realizadas:
                status = 'Realizado'
            elif fecha_baja and current_date >= fecha_baja:
                status = 'No Cumplido'
            elif current_date < today:
                status = 'No Cumplido'
            else:
                status = 'Pendiente/Programado'

            projected_activities.append({
                'equipo': equipo,
                'fecha_programada': current_date,
                'status': status,
            })

            current_date += relativedelta(months=freq)

    return projected_activities


def get_projected_maintenance_for_range(equipos_queryset, start_date, end_date, today):
    """
    Mantenimientos proyectados entre start_date y end_date (inclusivo).
    """
    from django.db.models import Max

    equipos = list(equipos_queryset)
    if not equipos:
        return []

    equipo_ids = [e.id for e in equipos]

    ultimas_mant = dict(
        Mantenimiento.objects.filter(equipo_id__in=equipo_ids)
        .values('equipo_id')
        .annotate(u=Max('fecha_mantenimiento'))
        .values_list('equipo_id', 'u')
    )
    ultimas_cal = dict(
        Calibracion.objects.filter(equipo_id__in=equipo_ids)
        .values('equipo_id')
        .annotate(u=Max('fecha_calibracion'))
        .values_list('equipo_id', 'u')
    )
    realizados_set = set(
        Mantenimiento.objects.filter(
            equipo_id__in=equipo_ids,
            fecha_mantenimiento__gte=start_date,
            fecha_mantenimiento__lte=end_date,
        ).values_list('equipo_id', 'fecha_mantenimiento__year', 'fecha_mantenimiento__month')
    )

    projected_maintenances = []

    for equipo in equipos:
        if not equipo.frecuencia_mantenimiento_meses:
            continue

        plan_start_date = (
            ultimas_mant.get(equipo.id)
            or ultimas_cal.get(equipo.id)
            or equipo.fecha_adquisicion
        )
        if not plan_start_date:
            continue

        freq = int(equipo.frecuencia_mantenimiento_meses)
        if freq <= 0:
            continue

        fecha_baja = None
        if equipo.estado == ESTADO_DE_BAJA:
            if hasattr(equipo, 'baja_registro') and equipo.baja_registro:
                fecha_baja = equipo.baja_registro.fecha_baja
                if fecha_baja < start_date:
                    continue
            else:
                continue

        current_date = plan_start_date
        while current_date < start_date:
            current_date += relativedelta(months=freq)

        while current_date <= end_date:
            realizados = (equipo.id, current_date.year, current_date.month) in realizados_set

            if realizados:
                status = 'Realizado'
            elif fecha_baja and current_date >= fecha_baja:
                status = 'No Cumplido'
            elif current_date < today:
                status = 'No Cumplido'
            else:
                status = 'Pendiente/Programado'

            projected_maintenances.append({
                'equipo': equipo,
                'fecha_programada': current_date,
                'status': status,
            })

            current_date += relativedelta(months=freq)

    return projected_maintenances


@login_required
def tortas_rango(request):
    """
    API: retorna datos para las 4 gráficas de torta filtradas por rango de meses.
    GET params: desde=YYYY-MM, hasta=YYYY-MM
    """
    import calendar as _calendar
    from collections import defaultdict

    desde_str = request.GET.get('desde', '')
    hasta_str = request.GET.get('hasta', '')

    if not desde_str or not hasta_str:
        return JsonResponse({'error': 'Parámetros desde y hasta son requeridos'}, status=400)

    try:
        desde_year, desde_month = map(int, desde_str.split('-'))
        hasta_year, hasta_month = map(int, hasta_str.split('-'))
        start_date = date(desde_year, desde_month, 1)
        last_day = _calendar.monthrange(hasta_year, hasta_month)[1]
        end_date = date(hasta_year, hasta_month, last_day)
    except (ValueError, AttributeError):
        return JsonResponse({'error': 'Formato inválido. Use YYYY-MM'}, status=400)

    if start_date > end_date:
        return JsonResponse({'error': 'El mes de inicio debe ser anterior al mes de fin'}, status=400)

    today = date.today()
    user = request.user

    selected_company_id = get_empresa_id_filtro(request)
    empresas_disponibles = Empresa.objects.filter(is_deleted=False)
    equipos_queryset = _get_equipos_queryset(user, selected_company_id, empresas_disponibles, request=request)
    equipos_para_dashboard = equipos_queryset.select_related('baja_registro')

    projected_cal = get_projected_activities_for_range(equipos_para_dashboard, 'calibracion', start_date, end_date, today)
    projected_comp = get_projected_activities_for_range(equipos_para_dashboard, 'comprobacion', start_date, end_date, today)
    projected_mant = get_projected_maintenance_for_range(equipos_para_dashboard, start_date, end_date, today)

    cal_data = _process_projected_activities_for_pie(projected_cal, 'cal')
    comp_data = _process_projected_activities_for_pie(projected_comp, 'comp')
    mant_data = _process_projected_activities_for_pie(projected_mant, 'mant')

    mant_tipo_counts = defaultdict(int)
    for mant in Mantenimiento.objects.filter(
        equipo__in=equipos_para_dashboard,
        fecha_mantenimiento__gte=start_date,
        fecha_mantenimiento__lte=end_date,
    ):
        mant_tipo_counts[mant.tipo_mantenimiento] += 1

    return JsonResponse({
        'cal': cal_data,
        'comp': comp_data,
        'mant': mant_data,
        'mant_tipo': {
            'labels': list(mant_tipo_counts.keys()),
            'data': list(mant_tipo_counts.values()),
        },
        'rango': {'desde': desde_str, 'hasta': hasta_str},
    })

def _foto_cumplimiento_de_request(request, anio_param):
    """Foto del año pedido para la empresa que ve el usuario, o (None, respuesta de error)."""
    from ..cumplimiento_anual import obtener_foto
    try:
        anio = int(anio_param)
    except (TypeError, ValueError):
        return None, JsonResponse({'error': 'Año inválido'}, status=400)
    if request.user.is_superuser:
        empresa_id = get_empresa_id_filtro(request)
        if not empresa_id or not str(empresa_id).isdigit():
            return None, JsonResponse({'error': 'Elige una empresa para ver su histórico'}, status=400)
        empresa = Empresa.objects.filter(id=empresa_id, is_deleted=False).first()
    else:
        empresa = get_empresa_activa(request)
    if empresa is None or anio >= date.today().year:
        return None, JsonResponse({'error': 'No hay histórico para ese año'}, status=404)
    foto = obtener_foto(empresa, anio)
    if foto is None:
        return None, JsonResponse({'error': f'No hay histórico guardado de {anio}'}, status=404)
    return foto, None


@login_required
def cumplimiento_anio(request):
    """
    API: tortas de cumplimiento de un año ya cerrado (foto guardada).
    GET params: anio=YYYY. Mismo formato que tortas_rango.
    """
    from ..cumplimiento_anual import datos_tortas
    foto, error = _foto_cumplimiento_de_request(request, request.GET.get('anio'))
    if error:
        return error
    return JsonResponse(datos_tortas(foto))
