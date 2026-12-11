# proyecto_c/proyecto_c/settings.py - VERSION MEJORADA

import os
from pathlib import Path
from django.contrib.messages import constants as messages
from django.core.exceptions import ImproperlyConfigured
import dj_database_url

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# ============================================================================
# SECRET_KEY CONFIGURATION - CRÍTICO PARA SEGURIDAD
# ============================================================================
# CORREGIDO: 2025-10-24 - Auditoría de Seguridad
# ANTES: Tenía valor por defecto expuesto en código (VULNERABILIDAD CRÍTICA)
# AHORA: Requiere configuración explícita desde variable de entorno
# ============================================================================

RENDER_EXTERNAL_HOSTNAME = os.environ.get('RENDER_EXTERNAL_HOSTNAME')

# Determinar si estamos en DEBUG antes de validar SECRET_KEY
DEBUG = os.environ.get('DEBUG_VALUE', 'False') == 'True'
if not RENDER_EXTERNAL_HOSTNAME:
    DEBUG = True  # Solo en desarrollo local

# Obtener SECRET_KEY de variable de entorno
SECRET_KEY = os.environ.get('SECRET_KEY')

if not SECRET_KEY:
    if DEBUG:
        # En desarrollo local, permitir valor temporal pero advertir
        import warnings
        warnings.warn(
            "⚠️ SECRET_KEY no configurado. Usando valor temporal de desarrollo.\n"
            "Para desarrollo: crea archivo .env con SECRET_KEY=tu-clave-aquí\n"
            "NUNCA uses esto en producción.",
            RuntimeWarning
        )
        SECRET_KEY = 'django-insecure-dev-only-temporary-key-DO-NOT-USE-IN-PRODUCTION-' + str(hash(BASE_DIR))
    else:
        # En producción, BLOQUEAR el inicio de la aplicación
        raise ImproperlyConfigured(
            "SECRET_KEY no está configurado en variables de entorno.\n"
            "Por seguridad, la aplicación no puede iniciar sin SECRET_KEY.\n"
            "Configura la variable de entorno SECRET_KEY en Render/AWS:\n"
            "1. Ve a tu dashboard de Render\n"
            "2. Environment Variables → Add\n"
            "3. SECRET_KEY = [valor-aleatorio-largo-y-seguro]\n"
            "Puedes generar uno con: python -c \"from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())\""
        )

ALLOWED_HOSTS = []

if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

# Custom domain for production
ALLOWED_HOSTS.append('app.sammetrologia.com')
ALLOWED_HOSTS.append('sam-9o6o.onrender.com')

# Si DEBUG es True, añade los hosts locales permitidos
if DEBUG:
    ALLOWED_HOSTS.append('localhost')
    ALLOWED_HOSTS.append('127.0.0.1')

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Aplicaciones de terceros
    'storages',
    'crispy_forms',
    'crispy_bootstrap5',
    # Mis aplicaciones
    'core',
]

CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap5'
CRISPY_TEMPLATE_PACK = 'bootstrap5'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.gzip.GZipMiddleware',  # Añadido para compresión
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'core.middleware.RateLimitMiddleware',  # Rate limiting para seguridad
    'core.middleware.SecurityHeadersMiddleware',  # Headers de seguridad adicionales
    'core.middleware.FileUploadSecurityMiddleware',  # Seguridad en uploads
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'core.middleware.SessionActivityMiddleware',  # Auto-logout inteligente (NUEVO 2025-11-19)
    'core.middleware.TerminosCondicionesMiddleware',  # Verificación de términos y condiciones
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'proyecto_c.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.aprobaciones_pendientes_count',
                'core.context_processors.modo_trabajo_context',
                'core.context_processors.sede_context',
                'core.context_processors.onboarding_context',
                'core.context_processors.csp_nonce',
            ],
        },
    },
]

WSGI_APPLICATION = 'proyecto_c.wsgi.application'

# ==============================================================================
# CONFIGURACIÓN DE BASE DE DATOS CON POOL DE CONEXIONES
# ==============================================================================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# Configuración de base de datos para producción (Render)
# Los correos de error ocultan DATABASE_URL/REDIS_URL (llevan la clave): core/reporte_errores.py
DEFAULT_EXCEPTION_REPORTER_FILTER = 'core.reporte_errores.FiltroReporteErrores'

DATABASE_URL = os.environ.get('DATABASE_URL')
if DATABASE_URL:
    DATABASES['default'] = dj_database_url.parse(DATABASE_URL)
    # Configuración optimizada para PostgreSQL
    DATABASES['default']['OPTIONS'] = {
        # Producción exige SSL. El CI (Postgres de GitHub Actions) no tiene SSL
        # y pone DB_SSLMODE=disable; sin esa variable siempre es 'require'.
        'sslmode': os.environ.get('DB_SSLMODE', 'require'),
        'connect_timeout': 10,
    }
    # Pool de conexiones para mejor performance
    DATABASES['default']['CONN_MAX_AGE'] = 600  # 10 minutos

# ==============================================================================
# CONFIGURACIÓN DE CACHE MEJORADA
# ==============================================================================
if RENDER_EXTERNAL_HOSTNAME:
    # En producción, usar Redis si está disponible
    REDIS_URL = os.environ.get('REDIS_URL')
    if REDIS_URL:
        CACHES = {
            'default': {
                'BACKEND': 'django_redis.cache.RedisCache',
                'LOCATION': REDIS_URL,
                'OPTIONS': {
                    'CLIENT_CLASS': 'django_redis.client.DefaultClient',
                    'CONNECTION_POOL_KWARGS': {
                        'max_connections': 20,
                        'retry_on_timeout': True,
                    },
                },
                'KEY_PREFIX': 'sam_metrologia',
                'TIMEOUT': 300,  # 5 minutos por defecto
            }
        }
    else:
        # Fallback a cache de base de datos
        CACHES = {
            'default': {
                'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
                'LOCATION': 'sam_cache_table',
                'TIMEOUT': 300,
                'OPTIONS': {
                    'MAX_ENTRIES': 1000,
                    'CULL_FREQUENCY': 3,
                }
            }
        }
else:
    # En desarrollo, usar cache local
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'sam-dev-cache',
            'TIMEOUT': 300,
            'OPTIONS': {
                'MAX_ENTRIES': 500,
                'CULL_FREQUENCY': 3,
            }
        }
    }

# ==============================================================================
# CONFIGURACIÓN DE LOGGING ESTRUCTURADO
# ==============================================================================
# Crear directorio de logs si no existe
LOGS_DIR = BASE_DIR / 'logs'
LOGS_DIR.mkdir(exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
        'json': {
            '()': 'pythonjsonlogger.jsonlogger.JsonFormatter',
            'format': '%(levelname)s %(asctime)s %(module)s %(funcName)s %(lineno)d %(message)s %(pathname)s %(process)d %(thread)d'
        } if not DEBUG else {
            'format': '{asctime} - {name} - {levelname} - {message}',
            'style': '{',
        }
    },
    'filters': {
        'require_debug_false': {
            '()': 'django.utils.log.RequireDebugFalse',
        },
        'require_debug_true': {
            '()': 'django.utils.log.RequireDebugTrue',
        },
    },
    'handlers': {
        'console': {
            'level': 'DEBUG' if DEBUG else 'INFO',
            'filters': ['require_debug_true'] if DEBUG else [],
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file_info': {
            'level': 'INFO',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': LOGS_DIR / 'sam_info.log',
            'maxBytes': 10*1024*1024,  # 10MB
            'backupCount': 5,
            'formatter': 'json' if not DEBUG else 'verbose',
            'encoding': 'utf-8',
            'delay': True,  # Evita PermissionError en Windows al rotar
        },
        'file_error': {
            'level': 'ERROR',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': LOGS_DIR / 'sam_errors.log',
            'maxBytes': 10*1024*1024,  # 10MB
            'backupCount': 10,
            'formatter': 'json' if not DEBUG else 'verbose',
            'encoding': 'utf-8',
            'delay': True,
        },
        'file_security': {
            'level': 'WARNING',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': LOGS_DIR / 'sam_security.log',
            'maxBytes': 10*1024*1024,  # 10MB
            'backupCount': 10,
            'formatter': 'json' if not DEBUG else 'verbose',
            'encoding': 'utf-8',
            'delay': True,
        },
        'mail_admins': {
            'level': 'ERROR',
            'filters': ['require_debug_false'],
            'class': 'django.utils.log.AdminEmailHandler',
            'formatter': 'verbose',
            'include_html': True,
        } if not DEBUG else {
            'class': 'logging.NullHandler',
        },
    },
    'root': {
        'level': 'INFO',
        'handlers': ['console', 'file_info'],
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file_info', 'file_error'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.security': {
            'handlers': ['file_security', 'mail_admins'],
            'level': 'WARNING',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['file_error', 'mail_admins'],
            'level': 'ERROR',
            'propagate': False,
        },
        'core': {
            'handlers': ['console', 'file_info', 'file_error'],
            'level': 'INFO',
            'propagate': False,
        },
        'core.security': {
            'handlers': ['file_security', 'mail_admins'],
            'level': 'WARNING',
            'propagate': False,
        },
        # Reducir ruido de AWS en logs
        'botocore': {
            'level': 'WARNING',
            'handlers': ['file_error'],
            'propagate': False,
        },
        's3transfer': {
            'level': 'WARNING',
            'handlers': ['file_error'],
            'propagate': False,
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {
            'min_length': 8,
        }
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

LANGUAGE_CODE = 'es-co'
TIME_ZONE = 'America/Bogota'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [
    BASE_DIR / 'core/static',
]

# Siempre define STATIC_ROOT, es necesario para collectstatic
STATIC_ROOT = BASE_DIR / 'staticfiles' 

# ==============================================================================
# CONFIGURACIÓN DE ALMACENAMIENTO S3-COMPATIBLE (AWS S3 / Cloudflare R2)
# ==============================================================================

# Obtiene las credenciales desde las variables de entorno
AWS_ACCESS_KEY_ID = os.environ.get('AWS_ACCESS_KEY_ID', '').strip()
AWS_SECRET_ACCESS_KEY = os.environ.get('AWS_SECRET_ACCESS_KEY', '').strip()
AWS_STORAGE_BUCKET_NAME = os.environ.get('AWS_STORAGE_BUCKET_NAME', '').strip()
AWS_S3_REGION_NAME = os.environ.get('AWS_S3_REGION_NAME', 'us-east-2').strip()

# Endpoint personalizado para proveedores S3-compatibles (Cloudflare R2, Backblaze B2, etc.)
# Si está definido, usa ese endpoint; si no, usa AWS S3 por defecto
AWS_S3_ENDPOINT_URL = os.environ.get('AWS_S3_ENDPOINT_URL', '').strip()

# Detectar si estamos usando Cloudflare R2 u otro proveedor S3-compatible
IS_CLOUDFLARE_R2 = 'r2.cloudflarestorage.com' in AWS_S3_ENDPOINT_URL

# Logging de configuración
import logging
logger = logging.getLogger(__name__)
if DEBUG:
    storage_provider = "Cloudflare R2" if IS_CLOUDFLARE_R2 else "AWS S3"
    logger.info(f"Storage Config - Provider: {storage_provider}, Bucket: {AWS_STORAGE_BUCKET_NAME}")

# Configuración S3/R2 mejorada con seguridad
if AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY and AWS_STORAGE_BUCKET_NAME:
    AWS_S3_SIGNATURE_VERSION = "s3v4"
    AWS_DEFAULT_ACL = None
    AWS_S3_USE_SSL = True
    AWS_QUERYSTRING_AUTH = True  # Necesario para R2 y URLs firmadas
    AWS_S3_FILE_OVERWRITE = False

    # Configurar endpoint y dominio según el proveedor
    if IS_CLOUDFLARE_R2:
        # Cloudflare R2: usar endpoint personalizado, sin custom domain público
        # Las URLs se generan con querystring auth
        AWS_S3_CUSTOM_DOMAIN = None  # R2 no tiene custom domain por defecto
        AWS_S3_OBJECT_PARAMETERS = {
            'CacheControl': 'max-age=86400',
            'ServerSideEncryption': 'AES256',
        }
        AWS_LOCATION = 'media'
        # Para R2, las URLs serán firmadas (querystring auth)
        MEDIA_URL = '/media/'  # Fallback, las URLs reales son firmadas
    else:
        # AWS S3: configuración tradicional
        if not AWS_S3_ENDPOINT_URL:
            AWS_S3_ENDPOINT_URL = f'https://s3.{AWS_S3_REGION_NAME}.amazonaws.com'
        AWS_S3_CUSTOM_DOMAIN = f'{AWS_STORAGE_BUCKET_NAME}.s3.{AWS_S3_REGION_NAME}.amazonaws.com'
        AWS_S3_OBJECT_PARAMETERS = {
            'CacheControl': 'max-age=86400',
            'ServerSideEncryption': 'AES256',
        }
        AWS_LOCATION = 'media'
        MEDIA_URL = f'https://{AWS_S3_CUSTOM_DOMAIN}/{AWS_LOCATION}/'

    # Usar storage personalizado para archivos media (Django 5.2+ style)
    # IMPORTANTE: WhiteNoise para static files sin compresión (evita problemas de manifest)
    # S3 solo para media files (uploads de usuarios)
    STORAGES = {
        "default": {
            "BACKEND": "proyecto_c.storages.S3MediaStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }

    # Backward compatibility
    DEFAULT_FILE_STORAGE = 'proyecto_c.storages.S3MediaStorage'
    STATICFILES_STORAGE = 'whitenoise.storage.CompressedStaticFilesStorage'
    
    # Configurar timeout y reintentos para S3
    AWS_S3_MAX_POOL_CONNECTIONS = 10
    AWS_S3_RETRIES = {
        'max_attempts': 3,
        'mode': 'adaptive'
    }
    
else:
    # Configuración local (Django 5.2+ style)
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }

    # Backward compatibility
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    MEDIA_URL = '/media/'
    MEDIA_ROOT = BASE_DIR / 'media'
    STATICFILES_STORAGE = 'whitenoise.storage.CompressedStaticFilesStorage'
    WHITENOISE_MAX_AGE = 3600

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Prepara para Django 6.0: URLField usará https por defecto
FORMS_URLFIELD_ASSUME_HTTPS = True

LOGIN_REDIRECT_URL = 'core:dashboard'
LOGIN_URL = 'core:login'
LOGOUT_REDIRECT_URL = 'core:login'

# Las plantillas comparan con 'success'/'error' o arman la clase 'alert-<tag>': el tag va sin 'alert-'.
MESSAGE_TAGS = {
    messages.DEBUG: 'debug',
    messages.INFO: 'info',
    messages.SUCCESS: 'success',
    messages.WARNING: 'warning',
    messages.ERROR: 'error',
}

# ==============================================================================
# CONFIGURACIÓN DE USUARIO PERSONALIZADO
# ==============================================================================
AUTH_USER_MODEL = 'core.CustomUser'

# Permite iniciar sesión con el username generado o con el correo electrónico
AUTHENTICATION_BACKENDS = [
    'core.auth_backends.EmailOrUsernameBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# ==============================================================================
# CONFIGURACIONES DE SEGURIDAD MEJORADAS
# ==============================================================================

if not DEBUG:
    # Configuraciones de seguridad para producción
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_HSTS_SECONDS = 31536000  # 1 año
    SECURE_REFERRER_POLICY = 'same-origin'
    
    # CSP básico (ajustar según necesidades específicas)
    SECURE_CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' fonts.googleapis.com; "
        "font-src 'self' fonts.gstatic.com; "
        "img-src 'self' data: https:; "
        "connect-src 'self';"
    )
    
    # Configurar HTTPS
    if RENDER_EXTERNAL_HOSTNAME:
        SECURE_SSL_REDIRECT = True
        SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

        # Configurar CSRF para Render y custom domain
        CSRF_TRUSTED_ORIGINS = [
            f'https://{RENDER_EXTERNAL_HOSTNAME}',
            'https://sam-9o6o.onrender.com',
            'https://app.sammetrologia.com',  # Custom domain
        ]

# ==============================================================================
# CONFIGURACIONES DE ARCHIVOS Y UPLOADS
# ==============================================================================

# Límites de archivos
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # 5MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10MB
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000

# Tipos de archivos permitidos
ALLOWED_FILE_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png', '.xlsx', '.docx']
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

# ==============================================================================
# CONFIGURACIONES DE PERFORMANCE
# ==============================================================================

# Configuración de sesiones
SESSION_ENGINE = 'django.contrib.sessions.backends.cached_db' if not DEBUG else 'django.contrib.sessions.backends.db'
SESSION_CACHE_ALIAS = 'default'
SESSION_COOKIE_AGE = 1800  # 30 minutos (controlado por SessionActivityMiddleware)
SESSION_SAVE_EVERY_REQUEST = False
SESSION_EXPIRE_AT_BROWSER_CLOSE = False  # Mantener sesión aunque cierre el navegador

# Configuración de cookies de seguridad
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_HTTPONLY = False  # Permitir acceso JS si es necesario (evita errores CSRF)
    CSRF_COOKIE_SAMESITE = 'Lax'
    CSRF_COOKIE_AGE = 28800  # 8 horas, igual que la sesión

# ==============================================================================
# CONFIGURACIÓN DE EMAIL (OPCIONAL)
# ==============================================================================
if not DEBUG:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
    EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
    EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True') == 'True'
    EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
    EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
    DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'noreply@sammetrologia.com')
    
    # Lista de administradores para notificaciones de error
    ADMINS = [
        ('Admin SAM', os.environ.get('ADMIN_EMAIL', 'metrologiasam@gmail.com')),
    ]
    MANAGERS = ADMINS
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# ==============================================================================
# CONFIGURACIÓN DE INTERNACIONALIZACIÓN MEJORADA
# ==============================================================================
USE_L10N = True
DATETIME_FORMAT = 'Y-m-d H:i'
DATE_FORMAT = 'Y-m-d'
TIME_FORMAT = 'H:i'

# ==============================================================================
# CONFIGURACIONES ESPECÍFICAS DE LA APLICACIÓN
# ==============================================================================

# Configuraciones de SAM Metrología
SAM_CONFIG = {
    'DEFAULT_EQUIPMENT_LIMIT': 5,
    'MAX_EQUIPMENT_LIMIT': 1000,
    'DEFAULT_TRIAL_PERIOD_DAYS': 30,
    'MAX_FILE_SIZE_MB': 10,
    'ALLOWED_IMAGE_FORMATS': ['jpg', 'jpeg', 'png'],
    'ALLOWED_DOCUMENT_FORMATS': ['pdf', 'xlsx', 'docx'],
    'CACHE_TIMEOUT_DASHBOARD': 300,  # 5 minutos
    'CACHE_TIMEOUT_REPORTS': 1800,   # 30 minutos
    'PAGINATION_SIZE': 100,
    'MAX_SEARCH_RESULTS': 100,
}

# Configuración de rate limiting
RATE_LIMIT_CONFIG = {
    'LOGIN_ATTEMPTS': {'limit': 5, 'period': 300},  # 5 intentos por 5 minutos
    'UPLOAD_FILES': {'limit': 10, 'period': 300},   # 10 uploads por 5 minutos
    'API_CALLS': {'limit': 100, 'period': 3600},    # 100 llamadas por hora
}

# ==============================================================================
# CONFIGURACIÓN DE PASARELA DE PAGOS — WOMPI
# ==============================================================================
# Obtener credenciales desde variables de entorno (nunca hardcodear)
# Sandbox (desarrollo): obtener en https://dashboard.wompi.co → modo prueba
# Producción: obtener en https://dashboard.wompi.co → modo producción
# Gemini API (chatbot de soporte) — obtener en https://aistudio.google.com/apikey
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')
# Modelo de Gemini. gemini-2.5-flash queda fuera de servicio el 2026-12-01.
# Se puede cambiar sin desplegar código con la variable de entorno GEMINI_MODEL.
GEMINI_MODEL = os.environ.get('GEMINI_MODEL', 'gemini-3.8-flash')

WOMPI_PUBLIC_KEY = os.environ.get('WOMPI_PUBLIC_KEY', '')
WOMPI_PRIVATE_KEY = os.environ.get('WOMPI_PRIVATE_KEY', '')
WOMPI_EVENTS_SECRET = os.environ.get('WOMPI_EVENTS_SECRET', '')
WOMPI_INTEGRITY_SECRET = os.environ.get('WOMPI_INTEGRITY_SECRET', '')
# True = sandbox (desarrollo), False = producción
WOMPI_SANDBOX = os.environ.get('WOMPI_SANDBOX', 'True') == 'True'

# ==============================================================================
# CONFIGURACIÓN DE TAREAS PROGRAMADAS (GitHub Actions)
# ==============================================================================
# Token de seguridad para autenticar llamadas de GitHub Actions
SCHEDULED_TASKS_TOKEN = os.environ.get('SCHEDULED_TASKS_TOKEN', '')

# ==============================================================================
# CONFIGURACIÓN DE MONITOREO Y MÉTRICAS (OPCIONAL)
# ==============================================================================
if RENDER_EXTERNAL_HOSTNAME:
    # Configuración básica para métricas en producción
    METRICS_CONFIG = {
        'ENABLED': True,
        'TRACK_USER_ACTIVITY': True,
        'TRACK_ERROR_RATES': True,
        'TRACK_PERFORMANCE': True,
    }
else:
    METRICS_CONFIG = {
        'ENABLED': False,
    }

# ==============================================================================
# VALIDACIÓN DE CONFIGURACIÓN
# ==============================================================================

# Verificar configuraciones críticas en producción
if not DEBUG and RENDER_EXTERNAL_HOSTNAME:
    required_env_vars = [
        'SECRET_KEY',
        'DATABASE_URL',
        'AWS_ACCESS_KEY_ID',
        'AWS_SECRET_ACCESS_KEY',
        'AWS_STORAGE_BUCKET_NAME',
    ]
    
    missing_vars = [var for var in required_env_vars if not os.environ.get(var)]
    if missing_vars:
        raise Exception(f"Variables de entorno faltantes en producción: {missing_vars}")

# Configuración específica para desarrollo
if DEBUG:
    # Permitir todas las IPs en desarrollo
    INTERNAL_IPS = [
        '127.0.0.1',
        'localhost',
    ]
    
    # Configuraciones para debugging
    DEBUG_TOOLBAR_CONFIG = {
        'SHOW_TOOLBAR_CALLBACK': lambda request: DEBUG,
    }

# Configuration summary logging
if DEBUG:
    logger.info(f"App Config - Debug: {DEBUG}, Host: {RENDER_EXTERNAL_HOSTNAME or 'local'}")
    logger.info(f"Storage Backend: {globals().get('DEFAULT_FILE_STORAGE', 'NO CONFIGURADO')}")