"""
Filtro para los correos de error ("[Django] ERROR", mail_admins).

El filtro estándar de Django oculta los ajustes cuyo nombre contiene API, TOKEN,
KEY, SECRET, PASS, SIGNATURE o HTTP_COOKIE. DATABASE_URL y REDIS_URL no coinciden
y llevan la clave dentro (postgres://usuario:clave@host/...): salían a la vista en
el correo (visto 2026-12-11). Aquí también se ocultan.
"""
import re

from django.views.debug import SafeExceptionReporterFilter


class FiltroReporteErrores(SafeExceptionReporterFilter):
    hidden_settings = re.compile(
        'API|TOKEN|KEY|SECRET|PASS|SIGNATURE|HTTP_COOKIE|DATABASE_URL|REDIS_URL|DSN|CREDENTIAL',
        flags=re.I,
    )
