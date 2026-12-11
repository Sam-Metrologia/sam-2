# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Reglas de trabajo con Duvan (LEER PRIMERO)

- **Hablar en español de Colombia, simple y sin tecnicismos.** Duvan es experto en metrología, no programador. Explicar qué cambia para el usuario de la plataforma, no el detalle del código.
- **Cuestionar antes de proponer:** ante una idea o pedido, decir primero riesgos, huecos o supuestos débiles.
- **Push a `main` = producción.** Render despliega `main` automáticamente (sale a clientes reales en minutos). Nunca trabajar directo en `main`.
- **Nunca hacer commit ni push sin que Duvan lo pida.** Preguntar antes de cambios grandes. Si dice "solo analizamos", no tocar ningún archivo.
- **Flujo para cada cambio:**
  1. `git checkout main && git pull` → `git checkout -b fix/nombre` o `feature/nombre`.
  2. Hacer el cambio + tests de regresión. Correr la suite completa: `python -m pytest`.
  3. `git add` solo los archivos del cambio (nunca `git add -A` ni `commit -a`).
  4. El hook de pre-commit actualiza `logs/last_test_results.json` y se cuela en el commit; si no es parte del cambio, sacarlo: `git checkout main -- logs/last_test_results.json && git add logs/last_test_results.json && git commit --amend --no-edit`.
  5. Cuando Duvan apruebe: `git push -u origin <rama>` → `git checkout main` → `git merge <rama> --ff-only` → `git push origin main`.
- **Migraciones:** se aplican solas al desplegar (el Start Command de Render es `python manage.py migrate && gunicorn ...`; NO usa `start.sh`). Revisar que no borren ni reescriban datos de clientes; si los datos viejos cambian, preguntar antes (Duvan suele decidir "aplica desde ahora, no recalcular lo viejo").
- **No hay acceso a la BD de producción** desde aquí. Local usa SQLite.
- **Gemini** (chat Señor SAM + lectura de certificados) se paga con saldo prepago; si responde 402, se acabó el saldo (no es un bug).
- **Colores:** la interfaz de la plataforma usa su azul `#2563eb` (themes.css) y no se cambia. La marca SAM para correos/marketing es azul marino `#0A2463`, azul `#1E3A8A`, dorado `#C5A572` (los correos de `templates/emails/` todavía usan `#003366`).
- **Al terminar un cambio importante**, actualizar la sección "Current Status" de este archivo (fecha, número de tests, qué cambió), para que la próxima sesión no lea datos viejos.

## Project Overview

SAM Metrologia is a Django-based metrology management system for ISO/IEC 17020:2012 compliance. It handles equipment tracking, calibration scheduling, maintenance management, intermediate verifications (comprobaciones), and company management for metrology businesses. The system supports multi-tenant companies with equipment limits and subscription plans.

**Norm:** ISO/IEC 17020:2012 (Inspection Bodies)
**Language:** Spanish (Colombia)
**Version:** 2.0.0

## Current Status (actualizado 2026-12-11)

- **Tests:** 2,329 passing, 1 skipped, 3 xfailed (verificado 2026-12-11; ~1-2 min con `-n auto` desde que las señales ya no recalculan stats)
- **Rendimiento (2026-12-05):** prueba de carga 1.600 equipos / 20 usuarios. Las señales de Equipo/Calibracion/Mantenimiento/Comprobacion ya NO recalculan stats: `Empresa.marcar_stats_desactualizadas()` (un UPDATE, `stats_fecha_calculo=None`); el dashboard recalcula una vez en la visita si están desactualizadas o son de otro día, con candado en caché `stats_recalc_lock_<empresa>` (reemplaza el cron diario, que no corría). Login (`core/views/admin.py` `user_login`) usa `form.get_user()` en vez de un segundo `authenticate()` (verificaba la clave dos veces). Resultado: p95 total 13 s → 5,1 s; subir certificado 11,2 s → 0,8 s. Pendiente: login bajo carga sigue ~11 s (20 entradas simultáneas; sin carga ~1,2 s: clave + primer dashboard por usuario). No subir plan de Render por ahora.
- **Histórico de cumplimiento anual (2026-12-09):** modelo `CumplimientoAnual` (empresa, año, `detalle` JSON por tipo con cada actividad programada y su estado, `mantenimientos_por_tipo`) en `core/models/cumplimiento.py`, lógica en `core/cumplimiento_anual.py`. El programa de un año NO se puede recalcular después (sale de la última actividad), por eso se guarda una foto: la actualiza `recalcular_stats_dashboard()` durante el año; en enero lo registrado tarde pasa a Realizado y lo pendiente a No Cumplido; desde el 1 de febrero queda congelada. Comando `foto_cumplimiento_anual` (+ endpoint `api/scheduled/cumplimiento-anual/` y workflow `cumplimiento-anual.yml`: 28-31 dic y todo enero). Dashboard: selector "Año cerrado" junto a Desde/Hasta (API `api/cumplimiento-anio/`; `get_chart_details` acepta `anio`). Años antes de 2026 no se pueden reconstruir. Tests: `tests/test_views/test_cumplimiento_anual.py`.
- **Espacio usado (2026-12-09):** ya no se le pregunta a R2 por cada archivo. Modelo `ArchivoMedido` (tamaño de cada archivo, anotado en pre/post_save al subir; los PDF generados se miden una vez con head_object) y `Empresa.get_total_storage_used_mb()` = suma (`core/almacenamiento.py`). Archivos viejos: comando `medir_almacenamiento` (corte por tiempo, retoma), endpoint `api/scheduled/medir-almacenamiento/` y workflow diario `medir-almacenamiento.yml`. Cuentan para el límite del plan TODOS los archivos medidos (decisión de Duvan 2026-12-09; antes no contaban documentos externos/internos de mantenimiento/comprobación ni `comprobacion_pdf`). Filtro `?empresa_id=grupo-<id>` en tablero y Panel de Decisiones redirige a la matriz (`tenancy.redirigir_filtro_grupo`).
- **Servidor (2026-12-11):** Render NO corre `start.sh` (Start Command: `python manage.py migrate && gunicorn proyecto_c.wsgi:application --bind 0.0.0.0:$PORT`), así que gunicorn corría con 1 trabajador y corte de 30 s. Ahora `gunicorn.conf.py` (lo lee solo): 2 trabajadores, 60 s, sin max_requests (cortaría lecturas IA). Vigilar memoria en Render. `medir-almacenamiento` corta a 20 s (se puede subir cuando se confirme el corte de 60 s).
- **Espacio y ZIP (2026-12-11):** también cuentan Procedimiento, BajaEquipo, PrestamoEquipo y Documento. `cleanup_zip_files` borra ZIP huérfanos (>6 h, sin ZipRequest vigente) en `zips/` y `zip_requests/<empresa>/`.
- **Backups (revisado 2026-12-11):** BD diaria OK desde 2026-12-04, pero: (1) los archivos de clientes (R2) no tienen copia; (2) los backups están en la misma cuenta Cloudflare; (3) el correo de alarma de `daily-backup.yml` falla en silencio (falta secreto `EMAIL_USERNAME`, Gmail 530); sí llegan los avisos propios de GitHub.
- **CI (2026-12-09):** vuelve a correr con Postgres (`DB_SSLMODE=disable` solo en CI; producción `require`). La auditoría usa `pip-audit -r requirements.txt` (antes `safety` revisaba sus propias librerías). Django 5.2.20, pypdf 6.21.4, sqlparse 0.6.1. Pendiente: Pillow, WeasyPrint, cryptography, svglib, urllib3, requests, lxml y otras (el job `security` sigue en rojo por eso).
- **Coverage:** 73.84% (medido 2026-12-04)
- **Incidente 2026-12-04:** el backup diario (`daily-backup.yml`) falló del 2026-10-30 al 2026-12-04 porque `ubuntu-latest` quitó `apt-key`; el CI de tests fallaba desde 2026-11-21 por versiones distintas de pytest entre `requirements.txt` y `requirements_test.txt`. Revisar `gh run list` de vez en cuando: los fallos de Actions no se ven en la plataforma.
- **Score:** 8.5/10 (estimado 2026-04-25) | Audit Plan → `auditorias/PLAN_AUDITORIA_2026-04.md`
- **Last Audit:** `auditorias/AUDITORIA_INTEGRAL_2026-04-25.md` — 18 hallazgos; 8 corregidos en sesión + 13 corregidos post-sesión (ver sección "Correcciones Post-Sesión" en el archivo de auditoría)
- **Bugs corregidos (2026-05-02):** 3 bugs en confirmaciones metrológicas → `tests/test_views/test_confirmacion_bugs.py` (9 tests de regresión):
  1. Gráfica v2 desaparecía en PDF al aprobar (`aprobaciones.py:277` — solo detectaba v1)
  2. `fecha_analisis` en PDF salía con fecha de hoy (`confirmacion.py:1111` — no se guardaba en `campos_comunes`)
  3. `fecha_analisis` se sobreescribía al abrir formulario existente (`confirmacion.py:486` — no leía `datos_guardados`)
- **Models paquete (2026-04):** `core/models.py` dividido en paquete `core/models/` — 12 módulos: `empresa`, `users`, `catalogs`, `equipment`, `activities`, `loans`, `documents`, `payments`, `common`, `system`, `_signals`, `__init__`. Imports sin cambio (`from core.models import Equipo` sigue funcionando).
- **Préstamos UX (2026-04-24):** Dashboard con secciones colapsables + filtro de búsqueda + chips de equipos disponibles agrupados por familia (clickeables → préstamo directo). Ver `core/templates/core/prestamos/dashboard.html`.
- **Multi-magnitud (2026-04-09):** Confirmaciones y comprobaciones soportan múltiples variables (tabs). Datos guardados en formato v2 `{magnitudes: [{nombre, unidad, puntos_medicion}]}`. Compatibilidad backward con v1 (`puntos_medicion` en raíz). PDF muestra tabla+gráfica por variable. Gráficas históricas (detalle equipo + hoja de vida) normalizadas por EMP (±1 = límite), una gráfica por variable.
- **Bug CORREGIDO:** `eliminar_equipo.html` → usa `confirmar_eliminacion.html` (equipment.py:955)
- **Decoradores confirmacion.py:** `@monitor_view` + `@trial_check` añadidos a todas las vistas; bug en `trial_check` con `empresa=None` corregido (base.py:185)
- **SSE R2 (2026-04-25):** `AWS_S3_OBJECT_PARAMETERS = {'ServerSideEncryption': 'AES256'}` añadido en `settings.py` para ambas ramas (R2 + AWS S3). Cloudflare R2 también encripta por defecto.
- **Coverage confirmacion.py:** 26% → 58.77% — nuevo archivo `tests/test_views/test_confirmacion_coverage.py` (36 tests)
- **Dashboard Cache:** Habilitado (5 min, invalidado por signals) + stats pre-computados en Empresa
- **Dependencies:** Actualizadas 2026-02-19 (32 CVEs corregidos)
- **Plan Trial/Onboarding/Pagos:** 98% completo (`docs/PLAN_TRIAL_ONBOARDING_PAGOS.md`)
- **Dashboard Pre-computado:** stats guardados en Empresa; desde 2026-12-05 se recalculan en la visita al dashboard (ver Rendimiento), no por cron
- **Chatbot IA "Señor SAM":** Gemini 3.8 Flash (configurable con GEMINI_MODEL) integrado como burbuja flotante (`core/views/chat.py`). Contexto en `CONTEXTO_SAM`. Historial persiste en localStorage por usuario; se borra al cerrar sesión. Requiere `GEMINI_API_KEY` en entorno.
- **Lectura de certificados con IA (2026-11):** `core/lectura_certificados.py` (Gemini lee el PDF de `Calibracion.documento_calibracion` → `LecturaCertificado.propuesta`, formato v2) + `core/views/lectura_ia.py`. Precarga la confirmación metrológica (no la guarda: el técnico revisa). Reglas: error del certificado se usa tal cual (`error_certificado` por punto; corrección → signo cambiado), si no viene se calcula; U en % → absoluta; una pestaña por tabla/frecuencia/eje/unidad; punto sin lectura ni error se descarta. Cola en BD (pendiente/procesando/listo/fallo) procesada por un hilo dentro del proceso web (no hay worker en Render); lecturas abandonadas por reinicio se retoman. Lectura masiva por empresa: solo superusuario, menú "Lectura de certificados IA" (`lectura-certificados/`, lista de empresas) → `empresas/<id>/lectura-certificados/`; lee la última calibración de cada equipo sin confirmación. Nombres de variable fijos (magnitud estándar · variante · condición) y se reusan los de confirmaciones anteriores del equipo para no partir la gráfica histórica (que agrupa por nombre). Botón "Siguiente pendiente" en la confirmación. Tests: `tests/test_views/test_lectura_certificados.py`. Ojo: la confirmación ahora guarda puntos con patrón 0 y negativos (antes solo > 0); punto en 0 con EMP en % = conformidad "N/A" (no cuenta para APTO).
- **Grupo matriz + sedes (2026-11):** `core/tenancy.py` resuelve la empresa activa; el superusuario con empresa en un grupo puede alternar (o "Todas las empresas") y `get_empresa_id_filtro(request)` aplica esa sede en listado, dashboard, informes y panel de decisiones. Listado de equipos: filtro Sedes con casillas, una, varias o todas (`?sede=8&sede=24` o `?sede=todas`, `get_empresas_consulta`; superusuario: `empresa_id=grupo-<id>`; si no son todas, pantalla y Excel dicen "parcial"), los de otra sede son solo consulta. Excel único (`core/excel_equipos.py`): Informes → Listado General (esta sede / todas) e `Informe_Consolidado.xlsx` de los ZIP (uno por sede); en grupo lleva el formato de la matriz. Se retiró "Dashboard Excel Completo". Búsqueda sin tildes, filtro de estado (predeterminado `activos`; `todos` incluye inactivos y de baja) y conteos: `core/busqueda_equipos.py`, compartido por listado y grupo. Transferir equipos permite elegir la sede de origen. Tests: `tests/test_views/test_grupo_sedes.py`.
- **Perfil Empresa + Onboarding:** Vista `editar_perfil_empresa` para Admin/Gerencia. Validación en pagos requiere `correos_facturacion`. Banner en dashboard si perfil incompleto.
- **UX:** Toggle modo oscuro en navbar (junto al username). Formulario trial simplificado (3 campos requeridos + sección colapsable).

## Project Structure

```
sam-2/
  manage.py                  # Django management
  pyproject.toml             # pytest + coverage config
  requirements.txt           # Production dependencies
  requirements_test.txt      # Test dependencies
  Dockerfile / Procfile       # Deploy config
  render.yaml                # Render.com deploy
  start.sh / build.sh        # Deploy scripts
  run_tests.sh / .bat        # Test runners
  terminos_condiciones_v1.0.html  # Legal terms (loaded by management command)

  core/                      # Main Django app (all business logic)
    models/                  # Models package (28 clases — dividido en módulos)
      __init__.py            # Re-exporta todo; `from core.models import Equipo` funciona
      empresa.py             # Empresa, PlanSuscripcion
      users.py               # CustomUser, roles
      equipment.py           # Equipo, BajaEquipo, NotificacionVencimiento
      activities.py          # Calibracion, Mantenimiento, Comprobacion
      loans.py               # PrestamoEquipo
      documents.py           # Documentos de aprobación
      payments.py            # Pagos, Suscripcion
      catalogs.py            # Catálogos y magnitudes
      common.py              # Modelos base / mixins
      system.py              # Sistema, TerminosYCondiciones
      _signals.py            # Todos los @receiver
    constants.py             # Centralized constants (327 lines)
    forms.py                 # All forms (1,742 lines)
    signals.py               # Cache invalidation signals
    urls.py                  # URL routing
    views/                   # Views organized by domain
      dashboard.py           # Main dashboard (optimized, cached)
      equipment.py           # Equipment CRUD
      reports.py             # PDF/Excel generation (3,699 lines)
      confirmacion.py        # Metrological confirmation
      comprobacion.py        # Intermediate verifications
      prestamos.py           # Equipment loans
      panel_decisiones.py    # Decision panel / analytics
      calendario.py          # Activity calendar
      aprobaciones.py        # Document approvals
      companies.py           # Company management
      activities.py          # Activity views
      maintenance.py         # Maintenance views
      admin.py               # Admin views
      scheduled_tasks_api.py # API for scheduled tasks
      chat.py                # Chatbot IA "Señor SAM" (Gemini 3.8 Flash (configurable con GEMINI_MODEL))
      terminos.py            # Terms & conditions
    services.py              # Business logic services
    services_new.py          # Optimized services (cache, file upload)
    monitoring.py            # System health monitoring
    notifications.py         # Notification system
    file_validators.py       # File upload validation
    storage_validators.py    # Storage limit validation
    zip_functions.py         # ZIP generation for equipment docs
    middleware.py            # Company middleware, security
    optimizations.py         # Query optimizations
    security.py              # Security utilities
    admin_services.py        # Admin business logic
    admin_views.py           # Admin extra views
    utils/                   # Utility modules
      analisis_financiero.py # Financial analysis
      decision_intelligence.py # Decision intelligence
      impersonation.py       # User impersonation
    static/                  # CSS, JS, images
    templates/               # App-specific templates
    templatetags/            # Custom template filters
    management/commands/     # Django management commands
    migrations/              # Database migrations

  proyecto_c/                # Django project settings
    settings.py              # Environment-based settings
    urls.py                  # Root URL config
    wsgi.py                  # WSGI entry point

  templates/                 # Global templates (base.html, etc.)

  tests/                     # All tests (pytest)
    conftest.py              # Shared fixtures
    factories.py             # Factory Boy factories
    test_critical/           # Critical flow tests
    test_integration/        # Integration tests
    test_models/             # Model tests
    test_monitoring/         # Monitoring tests
    test_notifications/      # Notification tests
    test_performance/        # Performance benchmarks
    test_security/           # Security tests
    test_services/           # Service layer tests
    test_views/              # View/endpoint tests
    test_zip/                # ZIP generation tests

  scripts/                   # Utility/diagnostic scripts (not auto-run)
  auditorias/                # Audit reports and plans
  docs/                      # Technical documentation
    PLAN_TRIAL_ONBOARDING_PAGOS.md  # Plan: trial + onboarding + pagos
    DEPENDENCY_MANAGEMENT.md         # Procedimiento actualizacion dependencias
    AUTO_UPDATE_DOCS.md              # Sistema auto-actualizacion docs
    BACKUP_RECOVERY.md               # Procedimiento backup/recovery
  backups/                   # Local backup files
  logs/                      # Application logs
  media/                     # Dev file uploads
  staticfiles/               # Collected static files
  htmlcov/                   # Coverage HTML report
```

## Development Commands

### Essential Commands
```bash
# Start development server
python manage.py runserver

# Apply database migrations
python manage.py migrate

# Create migrations after model changes
python manage.py makemigrations

# Create superuser
python manage.py createsuperuser

# Collect static files
python manage.py collectstatic

# Install dependencies
pip install -r requirements.txt

# Virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
```

### Testing
```bash
# Run all tests (recommended)
python -m pytest

# Run with coverage
python -m pytest --cov=core --cov-report=html --cov-report=term-missing

# Run specific test file
python -m pytest tests/test_views/test_dashboard.py -v

# Run by marker
python -m pytest -m integration

# Check for issues
python manage.py check
```

### Test Organization

Tests are in `tests/` (configured in pyproject.toml `testpaths`). Structure:

| Directory | Purpose | Key modules covered |
|-----------|---------|-------------------|
| test_critical/ | Critical business flows | Multi-tenant, core workflows |
| test_integration/ | End-to-end workflows | Auth, equipment, company flows |
| test_models/ | Model unit tests | Empresa, Equipo, Usuario |
| test_monitoring/ | System health | monitoring.py (81.58%) |
| test_notifications/ | Notifications | notifications.py (56.72%) |
| test_performance/ | Benchmarks, cache | Dashboard perf, cache invalidation |
| test_security/ | File security | file_validators.py |
| test_services/ | Service layer | services_new.py (72.73%) |
| test_views/ | Views & endpoints | All view modules |
| test_zip/ | ZIP generation | zip_functions.py (49.22%) |

**Testing best practices:**
1. Use mocks only for external I/O (storage, email, cache)
2. Test error handling and edge cases
3. Run full suite before commits: `python -m pytest`
4. Keep coverage above 57%

### Deployment
```bash
# Production (from start.sh)
python manage.py migrate --noinput
python manage.py collectstatic --noinput
gunicorn proyecto_c.wsgi:application

# ZIP processor
./start_zip_processor.sh
./stop_zip_processor.sh
./monitor_zip_system.sh
```

## Architecture

### Settings
Environment-based with automatic switching:
- **Dev**: SQLite, local storage, debug logging
- **Prod**: PostgreSQL (DATABASE_URL), AWS S3, JSON logging
- **Detection**: `RENDER_EXTERNAL_HOSTNAME` env var

### Multi-tenancy
All data is filtered by `empresa` (company). Key patterns:
- QuerySets: `Equipo.objects.filter(empresa=request.user.empresa)`
- Cache keys: `f"dashboard_{user.id}_{empresa_id}"`
- Middleware validates empresa on each request

### Caching
- **Dev**: Local memory cache
- **Prod + Redis**: Redis with connection pooling
- **Prod fallback**: Database cache (`sam_cache_table`)
- Dashboard cached for 5 min, auto-invalidated via signals

### Key Constants
All in `core/constants.py` - equipment states, loan states, service types, limits, messages, etc.

## Environment Variables

### Required (Production)
```
SECRET_KEY, DATABASE_URL, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,
AWS_STORAGE_BUCKET_NAME, AWS_S3_REGION_NAME, RENDER_EXTERNAL_HOSTNAME
```

### Optional
```
DEBUG_VALUE, REDIS_URL, EMAIL_HOST, EMAIL_HOST_USER,
EMAIL_HOST_PASSWORD, ADMIN_EMAIL, GEMINI_API_KEY
```

## Known Technical Debt

- `core/views/reports.py`: 3,699 lines (has helpers but still large)
- `core/forms.py`: 1,742 lines (should split by domain)
- Coverage gaps: confirmacion.py (58.77%), pagos.py (49.84%), zip_functions.py (49.22%)
- **CSP `unsafe-inline`**: 52 bloques `<script>` inline en 51 templates — requiere middleware de nonces. Estimado: 1-2 días. (Auditoría C2)
- `core/zip_optimizer.py` (473), `core/async_zip_improved.py` (579): verificar referencias (`grep -r "zip_optimizer\|async_zip_improved" . --include="*.py"`), eliminar si hay 0. (Auditoría A2)
- ISO 17020 módulos faltantes: quejas de clientes (7.9), no conformidades (8.7), imparcialidad (4.1)
- Admin cache sin aislamiento multi-tenant: clave `"admin_execution_history"` sin `empresa_id` en `core/admin_services.py`. (Auditoría H5)
- Chat historial sin validación de entrada (prompt injection via localStorage) en `core/views/chat.py`. (Auditoría C4)

## Backups

### PostgreSQL to Cloudflare R2
- Daily at 3:00 AM (Colombia) via GitHub Actions
- Script: `scripts/backup_to_s3.py`
- Retention: 180 days

### Soft Delete
- Companies: 180-day retention before permanent deletion
- Command: `python manage.py cleanup_deleted_companies`

## Security
- HTTPS + HSTS in production
- CSP headers, XSS protection
- Session: 8 hours, CSRF: 8 hours
- Custom user model: `core.CustomUser`
- File validation on all uploads
- Rate limiting configured

## Manual de Usuario

Sitio web estático del manual de la plataforma.
- **Ubicación:** `C:\Users\LENOVO\OneDrive\Escritorio\sam-website\manual-plataforma.html`
- **Versión actual:** v1.1 (Mayo 2026) — 21 secciones + Glosario (VIM JCGM 200:2012)
- **Secciones nuevas v1.1:** ★ Guía de inicio rápido · 2.5 Importación masiva desde Excel · G Glosario de términos
- Referencia normas: ILAC G8:09/2019 (reglas de decisión) · ILAC-G24:2022 (intervalos de calibración)
