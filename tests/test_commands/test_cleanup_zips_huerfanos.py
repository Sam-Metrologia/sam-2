"""
2026-12-10: la limpieza solo borraba ZIPs con un ZipRequest 'completed'; los demás
(solicitud fallida o ya borrada) se quedaban en R2 para siempre.
"""
import os
import time
from io import StringIO

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command


@pytest.fixture(autouse=True)
def _media_temporal(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': settings.STORAGES['staticfiles'],
    }


def _zip(nombre, horas_atras, carpeta='zips'):
    ruta = default_storage.save(f'{carpeta}/{nombre}', ContentFile(b'PK' + b'x' * 100))
    viejo = time.time() - horas_atras * 3600
    os.utime(default_storage.path(ruta), (viejo, viejo))
    return ruta


@pytest.mark.django_db
def test_borra_zips_huerfanos_viejos_y_respeta_los_recientes():
    viejo = _zip('viejo.zip', 48)
    reciente = _zip('reciente.zip', 1)

    out = StringIO()
    call_command('cleanup_zip_files', '--older-than-hours', '6', stdout=out)

    assert not default_storage.exists(viejo)
    assert default_storage.exists(reciente)
    assert 'Eliminados 1 ZIPs huérfanos' in out.getvalue()


@pytest.mark.django_db
def test_no_borra_un_zip_que_una_solicitud_vigente_usa(empresa_factory, user_factory):
    from core.models import ZipRequest
    empresa = empresa_factory()
    user = user_factory(empresa=empresa)
    ruta = _zip('en_cola.zip', 48)
    ZipRequest.objects.create(user=user, empresa=empresa, status='processing', position_in_queue=1, file_path=ruta)

    call_command('cleanup_zip_files', '--older-than-hours', '6', stdout=StringIO())

    assert default_storage.exists(ruta)


@pytest.mark.django_db
def test_dry_run_no_borra():
    viejo = _zip('viejo.zip', 48)
    call_command('cleanup_zip_files', '--older-than-hours', '6', '--dry-run', stdout=StringIO())
    assert default_storage.exists(viejo)


@pytest.mark.django_db
def test_tambien_limpia_zip_requests_por_empresa(empresa_factory, user_factory):
    """process_zip_queue guarda en zip_requests/<id_empresa>/: hay que entrar un nivel."""
    from core.models import ZipRequest
    empresa = empresa_factory()
    user = user_factory(empresa=empresa)
    viejo = _zip('viejo.zip', 48, carpeta=f'zip_requests/{empresa.id}')
    en_uso = _zip('listo.zip', 48, carpeta=f'zip_requests/{empresa.id}')
    ZipRequest.objects.create(user=user, empresa=empresa, status='completed', position_in_queue=1, file_path=en_uso)

    call_command('cleanup_zip_files', '--older-than-hours', '6', stdout=StringIO())

    assert not default_storage.exists(viejo)
    assert default_storage.exists(en_uso)
