# core/urls.py

from django.urls import path, reverse_lazy
from . import views
from . import admin_views
from . import zip_functions  # Import for ZIP system
from .views import confirmacion  # Import confirmacion module
from .views import lectura_ia  # Lectura automática de certificados (IA)
from .views import prestamos  # Import prestamos module
from .views import impersonation  # Import impersonation module for Modo Trabajo
# Eliminadas importaciones de debug (views_debug, views_debug_logo, views_fix_logos)
from django.contrib.auth import views as auth_views # Importar las vistas de autenticación de Django

app_name = 'core'

urlpatterns = [
    # Auto-registro de Trial (público)
    path('solicitar-trial/', views.solicitar_trial, name='solicitar_trial'),
    path('trial-exitoso/', views.trial_exitoso, name='trial_exitoso'),

    # Onboarding (API interna)
    path('onboarding/progreso/', views.onboarding_progreso, name='onboarding_progreso'),
    path('onboarding/completar-tour/', views.onboarding_completar_tour, name='onboarding_completar_tour'),

    # Setup usuarios post-compra
    path('usuarios/configurar-setup/', views.configurar_usuarios_setup, name='configurar_usuarios_setup'),

    # Módulo C: Pagos con Wompi
    path('planes/', views.planes, name='planes'),
    path('pagos/iniciar/', views.iniciar_pago, name='iniciar_pago'),
    path('pagos/iniciar-addon/', views.iniciar_addon_pago, name='iniciar_addon_pago'),
    path('pagos/resultado/', views.pago_resultado, name='pago_resultado'),
    path('pagos/no-disponible/', views.pago_no_disponible, name='pago_no_disponible'),
    path('pagos/webhook/', views.wompi_webhook, name='wompi_webhook'),
    path('pagos/renovacion-automatica/', views.toggle_renovacion_automatica, name='toggle_renovacion_automatica'),
    path('pagos/guardar-tarjeta/', views.guardar_tarjeta_autopago, name='guardar_tarjeta_autopago'),
    path('pagos/generar-link/', views.generar_link_pago, name='generar_link_pago'),
    path('pagar/<str:token>/', views.pagar_link, name='pagar_link'),
    path('pagar/<str:token>/confirmado/', views.pagar_link_confirmado, name='pagar_link_confirmado'),
    path('test-pago/', views.test_pago_view, name='test_pago_view'),  # TEMPORAL

    # Autenticación
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('password_change/', views.cambiar_password, name='password_change'),
    path('password_change/done/', views.password_change_done, name='password_change_done'),

    # Recuperación de contraseña (self-service, por correo)
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='registration/password_reset_form.html',
        email_template_name='registration/password_reset_email.html',
        subject_template_name='registration/password_reset_subject.txt',
        success_url=reverse_lazy('core:password_reset_done'),
    ), name='password_reset'),
    path('password-reset/hecho/', auth_views.PasswordResetDoneView.as_view(
        template_name='registration/password_reset_done.html',
    ), name='password_reset_done'),
    path('password-reset/confirmar/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='registration/password_reset_confirm.html',
        success_url=reverse_lazy('core:password_reset_complete'),
    ), name='password_reset_confirm'),
    path('password-reset/completo/', auth_views.PasswordResetCompleteView.as_view(
        template_name='registration/password_reset_complete.html',
    ), name='password_reset_complete'),

    # Sesión (NUEVO 2025-11-19)
    path('session-heartbeat/', views.session_heartbeat, name='session_heartbeat'),

    # Selector de sede (multi-sede, GERENCIA de empresa matriz)
    path('sede/cambiar/', views.cambiar_sede, name='cambiar_sede'),
    path('sede/transferir-equipos/', views.transferir_equipos, name='transferir_equipos'),

    # Términos y Condiciones
    path('terminos-condiciones/', views.aceptar_terminos, name='aceptar_terminos'),
    path('terminos-condiciones/rechazar/', views.rechazar_terminos, name='rechazar_terminos'),
    path('terminos-condiciones/pdf/', views.ver_terminos_pdf, name='ver_terminos_pdf'),
    path('terminos-condiciones/ver/', views.ver_terminos_html, name='ver_terminos_html'),
    path('mi-aceptacion-terminos/', views.mi_aceptacion_terminos, name='mi_aceptacion_terminos'),

    # Perfil de usuario
    path('perfil/', views.perfil_usuario, name='perfil_usuario'),

    # Perfil de empresa (auto-edición por Admin/Gerencia)
    path('empresa/perfil/', views.editar_perfil_empresa, name='editar_perfil_empresa'),

    # Chat de soporte con IA
    path('chat/ayuda/', views.chat_ayuda, name='chat_ayuda'),

    # Dashboard
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard-gerencia/', views.dashboard_gerencia, name='dashboard_gerencia'),
    path('panel-decisiones/', views.panel_decisiones, name='panel_decisiones'),
    path('api/equipos-salud-detalles/', views.get_equipos_salud_detalles, name='get_equipos_salud_detalles'),
    path('exportar_analisis_financiero/', views.exportar_analisis_financiero_excel, name='exportar_analisis_financiero'),
    path('api/chart-details/', views.get_chart_details, name='get_chart_details'),
    path('api/tortas-rango/', views.tortas_rango, name='tortas_rango'),
    path('api/cumplimiento-anio/', views.cumplimiento_anio, name='cumplimiento_anio'),

    # Equipos
    path('', views.home, name='home'), # Listado de equipos como página principal
    path('equipos/añadir/', views.añadir_equipo, name='añadir_equipo'),
    path('equipos/<int:pk>/', views.detalle_equipo, name='detalle_equipo'),
    path('equipos/<int:pk>/editar/', views.editar_equipo, name='editar_equipo'),
    path('equipos/<int:pk>/eliminar/', views.eliminar_equipo, name='eliminar_equipo'),
    path('equipos/eliminar-masivo/', views.equipos_eliminar_masivo, name='equipos_eliminar_masivo'),  # NUEVO 2025-11-19
    path('equipos/<int:equipo_pk>/dar_baja/', views.dar_baja_equipo, name='dar_baja_equipo'),
    path('equipos/<int:equipo_pk>/inactivar/', views.inactivar_equipo, name='inactivar_equipo'),
    path('equipos/<int:equipo_pk>/activar/', views.activar_equipo, name='activar_equipo'),
    path('equipos/importar_excel/', views.importar_equipos_excel, name='importar_equipos_excel'),
    path('equipos/plantilla_excel/', views.descargar_plantilla_excel, name='descargar_plantilla_excel'), 

    # Calibraciones
    path('equipos/<int:equipo_pk>/calibraciones/añadir/', views.añadir_calibracion, name='añadir_calibracion'),
    path('equipos/<int:equipo_pk>/calibraciones/<int:pk>/editar/', views.editar_calibracion, name='editar_calibracion'),
    path('equipos/<int:equipo_pk>/calibraciones/<int:pk>/eliminar/', views.eliminar_calibracion, name='eliminar_calibracion'),

    # Confirmación Metrológica e Intervalos de Calibración (NUEVO 2025-11-29)
    path('equipos/<int:equipo_id>/confirmacion-metrologica/', views.confirmacion_metrologica, name='confirmacion_metrologica'),
    path('equipos/<int:equipo_id>/intervalos-calibracion/', views.intervalos_calibracion, name='intervalos_calibracion'),
    path('equipos/<int:equipo_id>/confirmacion-metrologica/pdf/', views.generar_pdf_confirmacion, name='generar_pdf_confirmacion'),
    path('equipos/<int:equipo_id>/intervalos-calibracion/pdf/', views.generar_pdf_intervalos, name='generar_pdf_intervalos'),
    path('equipos/<int:equipo_id>/confirmacion-metrologica/guardar/', views.guardar_confirmacion, name='guardar_confirmacion'),
    path('equipos/<int:equipo_id>/confirmacion-metrologica/preview-grafica/', confirmacion.preview_grafica_confirmacion, name='preview_grafica_confirmacion'),
    path('empresas/actualizar-formato/', confirmacion.actualizar_formato_empresa, name='actualizar_formato_empresa'),

    # Lectura automática de certificados con IA (2026-11)
    path('calibracion/<int:calibracion_id>/lectura-ia/solicitar/', lectura_ia.solicitar_lectura_certificado, name='solicitar_lectura_certificado'),
    path('calibracion/<int:calibracion_id>/lectura-ia/estado/', lectura_ia.estado_lectura_certificado, name='estado_lectura_certificado'),
    path('calibracion/<int:calibracion_id>/lectura-ia/descartar/', lectura_ia.descartar_lectura_certificado, name='descartar_lectura_certificado'),
    path('empresas/<int:empresa_id>/lectura-certificados/', lectura_ia.lectura_masiva_empresa, name='lectura_masiva_empresa'),
    path('empresas/<int:empresa_id>/lectura-certificados/detener/', lectura_ia.detener_lectura_masiva, name='detener_lectura_masiva'),
    path('lectura-certificados/', lectura_ia.lectura_certificados_indice, name='lectura_certificados_indice'),

    # Sistema de Aprobaciones
    path('aprobaciones/', views.pagina_aprobaciones, name='aprobaciones'),
    path('calibracion/<int:calibracion_id>/aprobar-confirmacion/', views.aprobar_confirmacion, name='aprobar_confirmacion'),
    path('calibracion/<int:calibracion_id>/rechazar-confirmacion/', views.rechazar_confirmacion, name='rechazar_confirmacion'),
    path('calibracion/<int:calibracion_id>/aprobar-intervalos/', views.aprobar_intervalos, name='aprobar_intervalos'),
    path('calibracion/<int:calibracion_id>/rechazar-intervalos/', views.rechazar_intervalos, name='rechazar_intervalos'),
    path('comprobacion/<int:comprobacion_id>/aprobar/', views.aprobar_comprobacion, name='aprobar_comprobacion'),
    path('comprobacion/<int:comprobacion_id>/rechazar/', views.rechazar_comprobacion, name='rechazar_comprobacion'),

    # Comprobación Metrológica
    path('equipos/<int:equipo_id>/comprobacion-metrologica/', views.comprobacion_metrologica_view, name='comprobacion_metrologica'),
    path('equipos/<int:equipo_id>/comprobacion-metrologica/guardar/', views.guardar_comprobacion_json, name='guardar_comprobacion_json'),
    path('equipos/<int:equipo_id>/comprobacion-metrologica/pdf/', views.generar_pdf_comprobacion, name='generar_pdf_comprobacion'),

    # Mantenimientos con Actividades (Nuevo Sistema)
    path('equipos/<int:equipo_id>/mantenimiento-actividades/', views.mantenimiento_actividades_view, name='mantenimiento_actividades'),
    path('equipos/<int:equipo_id>/mantenimiento-actividades/guardar/', views.guardar_mantenimiento_json, name='guardar_mantenimiento_json'),
    path('equipos/<int:equipo_id>/mantenimiento-actividades/pdf/', views.generar_pdf_mantenimiento, name='generar_pdf_mantenimiento'),

    # Mantenimientos
    path('equipos/<int:equipo_pk>/mantenimientos/añadir/', views.añadir_mantenimiento, name='añadir_mantenimiento'),
    path('equipos/<int:equipo_pk>/mantenimientos/<int:pk>/editar/', views.editar_mantenimiento, name='editar_mantenimiento'),
    path('equipos/<int:equipo_pk>/mantenimientos/<int:pk>/eliminar/', views.eliminar_mantenimiento, name='eliminar_mantenimiento'),
    path('equipos/<int:equipo_pk>/mantenimientos/<int:pk>/detalle/', views.detalle_mantenimiento, name='detalle_mantenimiento'),
    path('mantenimientos/<int:mantenimiento_pk>/archivo/', views.ver_archivo_mantenimiento, name='ver_archivo_mantenimiento'),

    # Comprobaciones
    path('equipos/<int:equipo_pk>/comprobaciones/añadir/', views.añadir_comprobacion, name='añadir_comprobacion'),
    path('equipos/<int:equipo_pk>/comprobaciones/<int:pk>/editar/', views.editar_comprobacion, name='editar_comprobacion'),
    path('equipos/<int:equipo_pk>/comprobaciones/<int:pk>/eliminar/', views.eliminar_comprobacion, name='eliminar_comprobacion'),

    # Ubicaciones
    path('ubicaciones/', views.listar_ubicaciones, name='listar_ubicaciones'),
    path('ubicaciones/añadir/', views.añadir_ubicacion, name='añadir_ubicacion'),
    path('ubicaciones/<int:pk>/editar/', views.editar_ubicacion, name='editar_ubicacion'),
    path('ubicaciones/<int:pk>/eliminar/', views.eliminar_ubicacion, name='eliminar_ubicacion'),

    # Proveedores (General)
    path('proveedores/', views.listar_proveedores, name='listar_proveedores'),
    path('proveedores/añadir/', views.añadir_proveedor, name='añadir_proveedor'),
    path('proveedores/<int:pk>/editar/', views.editar_proveedor, name='editar_proveedor'),
    path('proveedores/<int:pk>/eliminar/', views.eliminar_proveedor, name='eliminar_proveedor'),
    path('proveedores/<int:pk>/detalle/', views.detalle_proveedor, name='detalle_proveedor'),

    # Procedimientos
    path('procedimientos/', views.listar_procedimientos, name='listar_procedimientos'),
    path('procedimientos/añadir/', views.añadir_procedimiento, name='añadir_procedimiento'),
    path('procedimientos/<int:pk>/editar/', views.editar_procedimiento, name='editar_procedimiento'),
    path('procedimientos/<int:pk>/eliminar/', views.eliminar_procedimiento, name='eliminar_procedimiento'),

    # Empresas
    path('empresas/', views.listar_empresas, name='listar_empresas'),
    path('empresas/añadir/', views.añadir_empresa, name='añadir_empresa'),
    path('empresas/<int:pk>/', views.detalle_empresa, name='detalle_empresa'),
    path('empresas/<int:pk>/editar/', views.editar_empresa, name='editar_empresa'),
    path('empresas/<int:pk>/eliminar/', views.eliminar_empresa, name='eliminar_empresa'),
    path('empresas/<int:empresa_pk>/añadir_usuario/', views.añadir_usuario_a_empresa, name='añadir_usuario_a_empresa'),
    path('empresas/<int:pk>/editar_formato/', views.editar_empresa_formato, name='editar_empresa_formato'),
    path('empresas/<int:empresa_id>/activar_plan_pagado/', views.activar_plan_pagado, name='activar_plan_pagado'),
    path('empresas/<int:empresa_id>/toggle_prestamos/', views.toggle_modulo_prestamos, name='toggle_modulo_prestamos'),

    # Usuarios
    path('usuarios/', views.listar_usuarios, name='listar_usuarios'),
    path('usuarios/por-empresa/', views.usuarios_por_empresa, name='usuarios_por_empresa'),
    path('usuarios/añadir/', views.añadir_usuario, name='añadir_usuario'),
    path('usuarios/crear/', views.crear_usuario_empresa, name='crear_usuario_empresa'),
    path('usuarios/<int:pk>/editar/', views.editar_usuario, name='editar_usuario'), 
    path('usuarios/<int:pk>/eliminar/', views.eliminar_usuario, name='eliminar_usuario'),
    path('usuarios/<int:pk>/', views.detalle_usuario, name='detalle_usuario'),
    path('usuarios/<int:pk>/cambiar_password/', views.change_user_password, name='change_user_password'),
    # URL de redirección temporal para compatibilidad con URLs antiguas
    path('usuarios/<int:pk>/password/', views.redirect_to_change_password, name='redirect_to_change_password'),
    path('usuarios/toggle_active/', views.toggle_user_active_status, name='toggle_user_active_status'), # <--- AÑADIR ESTA LÍNEA
    path('usuarios/toggle_download_permission/', views.toggle_download_permission, name='toggle_download_permission'),

    # API endpoints para progreso en tiempo real (Fase 3)
    path('api/zip-progress/', views.zip_progress_api, name='zip_progress_api'),
    path('api/notifications/', views.notifications_api, name='notifications_api'),

    # Dashboard de monitoreo del sistema (solo superusuarios)
    path('system-monitor/', views.system_monitor_dashboard, name='system_monitor'),

    # Informes
    path('informes/', views.informes, name='informes'),
    path('informes/generar_zip/', views.generar_informe_zip, name='generar_informe_zip'),
    path('informes/vencimientos_pdf/', views.informe_vencimientos_pdf, name='informe_vencimientos_pdf'),
    path('informes/actividades_programadas/', views.programmed_activities_list, name='programmed_activities_list'),
    path('informes/exportar_excel/', views.exportar_equipos_excel, name='exportar_equipos_excel'),
    path('informes/hoja_vida_pdf/<int:pk>/', views.generar_hoja_vida_pdf, name='generar_hoja_vida_pdf'),

    # Calendario de Actividades
    path('calendario/', views.calendario_actividades, name='calendario_actividades'),
    path('api/calendario/eventos/', views.calendario_eventos_api, name='calendario_eventos_api'),
    path('calendario/exportar-ical/', views.calendario_exportar_ical, name='calendario_exportar_ical'),

    # URL para AJAX de actualización de formato de empresa (se mantiene para usos AJAX específicos)
    path('update_empresa_formato/', views.update_empresa_formato, name='update_empresa_formato'),
    # NUEVA: URL para el endpoint AJAX de añadir mensajes
    path('add_message/', views.add_message, name='add_message'),

    # Acceso Denegado
    path('access_denied/', views.access_denied, name='access_denied'),

    # Panel de Administración del Sistema (solo superusuarios)
    path('admin/system/', admin_views.admin_dashboard, name='admin_dashboard'),
    path('admin/system/maintenance/', admin_views.system_maintenance, name='admin_maintenance'),
    path('admin/system/notifications/', admin_views.system_notifications, name='admin_notifications'),
    path('admin/system/backup/', admin_views.system_backup, name='admin_backup'),
    path('admin/system/backup/download/<path:filename>/', admin_views.download_backup, name='download_backup'),
    path('admin/system/monitoring/', admin_views.system_monitoring, name='admin_monitoring'),
    path('admin/system/schedule/', admin_views.system_schedule, name='admin_schedule'),
    path('admin/system/email/', admin_views.email_configuration, name='admin_email_config'),
    path('admin/system/history/', admin_views.execution_history, name='admin_history'),
    path('admin/system/tests/', admin_views.run_tests_panel, name='run_tests_panel'),
    path('admin/system/validacion-software/', admin_views.reporte_validacion_software, name='reporte_validacion_software'),

    # API endpoints para el panel de administración
    path('api/admin/status/', admin_views.api_system_status, name='api_system_status'),
    path('api/admin/execute/', admin_views.api_execute_command, name='api_execute_command'),

    # Diagnóstico temporal de cache
    path('cache_diagnostics/', views.cache_diagnostics, name='cache_diagnostics'),

    # Sistema de Cola para ZIP
    path('solicitar_zip/', zip_functions.solicitar_zip, name='solicitar_zip'),
    path('zip_status/<int:request_id>/', zip_functions.zip_status, name='zip_status'),
    path('download_zip/<int:request_id>/', zip_functions.download_zip, name='download_zip'),
    path('cancel_zip/<int:request_id>/', zip_functions.cancel_zip_request, name='cancel_zip_request'),
    path('my_zip_requests/', zip_functions.my_zip_requests, name='my_zip_requests'),
    # Endpoint para procesamiento compatible con Render
    path('trigger_zip_processing/', zip_functions.trigger_zip_processing, name='trigger_zip_processing'),
    # Procesamiento manual para superusuarios
    path('manual_process_zip/', zip_functions.manual_process_zip, name='manual_process_zip'),

    # URLs para eliminación suave y restauración de empresas
    path('admin/companies/deleted/', admin_views.deleted_companies, name='deleted_companies'),
    path('admin/companies/<int:empresa_id>/restore/', admin_views.restore_company, name='restore_company'),
    path('admin/companies/<int:empresa_id>/soft-delete/', admin_views.soft_delete_company, name='soft_delete_company'),
    path('admin/companies/cleanup/', admin_views.cleanup_old_companies, name='cleanup_old_companies'),

    # === URLs DE DEBUG ELIMINADAS ===
    # Eliminadas rutas de debug: s3_diagnostics, file_upload_test, logo_diagnostics,
    # test_logo_upload, fix_mi_logo, lista_empresas_sin_logo

    # ==============================================================================
    # SISTEMA DE MANTENIMIENTO WEB (Solo Superusuarios)
    # ==============================================================================
    path('maintenance/', views.maintenance_dashboard, name='maintenance_dashboard'),
    path('maintenance/task/create/', views.create_maintenance_task, name='create_maintenance_task'),
    path('maintenance/task/<int:task_id>/', views.maintenance_task_detail, name='maintenance_task_detail'),
    path('maintenance/tasks/', views.maintenance_task_list, name='maintenance_task_list'),
    path('maintenance/health/check/', views.run_system_health_check, name='run_system_health_check'),
    path('maintenance/health/<int:check_id>/', views.system_health_detail, name='system_health_detail'),
    path('maintenance/health/history/', views.system_health_history, name='system_health_history'),

    # APIs para auto-refresh
    path('api/maintenance/task/<int:task_id>/status/', views.task_status_api, name='task_status_api'),
    path('api/maintenance/task/<int:task_id>/logs/', views.task_logs_api, name='task_logs_api'),

    # ==============================================================================
    # API PARA TAREAS PROGRAMADAS (GitHub Actions)
    # ==============================================================================
    path('api/scheduled/health/', views.scheduled_health_check, name='scheduled_health_check'),
    path('api/scheduled/notifications/daily/', views.trigger_daily_notifications, name='trigger_daily_notifications'),
    path('api/scheduled/notifications/weekly-upcoming/', views.trigger_weekly_upcoming_notifications, name='trigger_weekly_upcoming_notifications'),
    path('api/scheduled/notifications/biweekly-upcoming/', views.trigger_biweekly_upcoming_notifications, name='trigger_biweekly_upcoming_notifications'),
    path('api/scheduled/notifications/monthly-ahead/', views.trigger_monthly_ahead_notifications, name='trigger_monthly_ahead_notifications'),
    path('api/scheduled/maintenance/daily/', views.trigger_daily_maintenance, name='trigger_daily_maintenance'),
    path('api/scheduled/cleanup/zips/', views.trigger_cleanup_zips, name='trigger_cleanup_zips'),
    path('api/scheduled/notifications/weekly-overdue/', views.trigger_weekly_overdue, name='trigger_weekly_overdue'),
    path('api/scheduled/check-trials/', views.trigger_check_trials, name='trigger_check_trials'),
    path('api/scheduled/cumplimiento-anual/', views.trigger_cumplimiento_anual, name='trigger_cumplimiento_anual'),
    path('api/scheduled/medir-almacenamiento/', views.trigger_medir_almacenamiento, name='trigger_medir_almacenamiento'),
    path('api/scheduled/cleanup/notifications/', views.trigger_cleanup_notifications, name='trigger_cleanup_notifications'),
    path('api/scheduled/renovaciones/', views.trigger_cobrar_renovaciones, name='trigger_cobrar_renovaciones'),

    # ==============================================================================
    # SISTEMA DE PRÉSTAMOS DE EQUIPOS
    # ==============================================================================
    path('prestamos/', prestamos.listar_prestamos, name='listar_prestamos'),
    path('prestamos/nuevo/', prestamos.crear_prestamo, name='crear_prestamo'),
    path('prestamos/<int:pk>/', prestamos.detalle_prestamo, name='detalle_prestamo'),
    path('prestamos/<int:pk>/editar/', prestamos.editar_prestamo, name='editar_prestamo'),
    path('prestamos/<int:pk>/cancelar/', prestamos.cancelar_prestamo, name='cancelar_prestamo'),
    path('prestamos/<int:pk>/devolver/', prestamos.devolver_equipo, name='devolver_equipo'),
    path('prestamos/grupo/<int:prestamo_pk>/editar/', prestamos.editar_grupo_prestamos, name='editar_grupo_prestamos'),
    path('prestamos/grupo/<int:prestamo_pk>/devolver-todos/', prestamos.devolver_todos, name='devolver_todos'),
    path('prestamos/dashboard/', prestamos.dashboard_prestamos, name='dashboard_prestamos'),
    path('prestamos/historial/<int:equipo_id>/', prestamos.historial_equipo, name='historial_equipo'),
    path('prestamos/equipos-disponibles/', prestamos.equipos_disponibles, name='equipos_disponibles'),
    path('prestamos/equipos-prestados/', prestamos.equipos_prestados, name='equipos_prestados'),

    # ==============================================================================
    # MODO TRABAJO (Impersonación para Superusuarios)
    # ==============================================================================
    path('modo-trabajo/iniciar/', impersonation.iniciar_modo_trabajo, name='iniciar_modo_trabajo'),
    path('modo-trabajo/salir/', impersonation.salir_modo_trabajo, name='salir_modo_trabajo'),
    path('modo-trabajo/usuarios/<int:empresa_id>/', impersonation.obtener_usuarios_empresa, name='obtener_usuarios_empresa'),
    path('modo-trabajo/estado/', impersonation.estado_modo_trabajo, name='estado_modo_trabajo'),
]