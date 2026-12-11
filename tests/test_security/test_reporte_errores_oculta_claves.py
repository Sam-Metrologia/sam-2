"""2026-12-11: el correo "[Django] ERROR" mostraba DATABASE_URL con la clave de Postgres."""
from django.test import RequestFactory
from django.views.debug import ExceptionReporter


def _correo_html(settings):
    request = RequestFactory().get('/core/dashboard/')
    try:
        raise RuntimeError('falla de prueba')
    except RuntimeError as exc:
        import sys
        return ExceptionReporter(request, *sys.exc_info()).get_traceback_html()


def test_correo_de_error_no_muestra_la_clave_de_la_base(settings):
    settings.DATABASE_URL = 'postgres://sam:CLAVE-SUPER-SECRETA@db.render.com/sam'
    settings.REDIS_URL = 'redis://:OTRA-CLAVE@redis:6379/0'
    html = _correo_html(settings)
    assert 'CLAVE-SUPER-SECRETA' not in html
    assert 'OTRA-CLAVE' not in html
    assert 'DATABASE_URL' in html  # el nombre sigue, el valor va oculto con ********
