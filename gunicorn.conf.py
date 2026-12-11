# Configuración de gunicorn. Gunicorn lee este archivo solo (está en la carpeta
# desde donde arranca), así que aplica aunque el Start Command de Render sea
# "python manage.py migrate && gunicorn proyecto_c.wsgi:application --bind 0.0.0.0:$PORT"
# (que no usa start.sh). Hasta 2026-12-11 corría con los valores por defecto:
# 1 trabajador y corte a los 30 s (un PDF pesado dejaba a todos en fila).
#
# - 2 trabajadores: si uno está ocupado, el otro atiende. Ojo con la memoria del
#   plan de Render (cada trabajador carga Django completo).
# - 60 s: suficiente para PDFs y reportes pesados, sin que una página colgada
#   bloquee un trabajador demasiado tiempo.
# - Sin max_requests: reiniciar trabajadores cortaría lecturas de certificados
#   con IA que corren en un hilo dentro del proceso.
import os

workers = int(os.environ.get('WEB_CONCURRENCY', 2))
timeout = int(os.environ.get('GUNICORN_TIMEOUT', 60))
keepalive = 5
