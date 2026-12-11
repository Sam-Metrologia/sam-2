"""
Espacio usado = suma del tamaño anotado de cada archivo (ArchivoMedido),
sin preguntarle a R2 en cada visita al tablero (antes ~16 s con 300-500 equipos
y el número salía parcial).
"""
from datetime import date
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command

from core.almacenamiento import medir_pendientes, uso_bytes
from core.models import ArchivoMedido, Calibracion, Comprobacion, Equipo


def _pdf(nombre, kb):
    return SimpleUploadedFile(nombre, b'%PDF-1.4 ' + b'x' * (kb * 1024 - 9), content_type='application/pdf')


def _equipo(empresa, codigo='EQ-1', **extra):
    return Equipo.objects.create(empresa=empresa, codigo_interno=codigo, nombre='Balanza',
                                 tipo_equipo='Equipo de Medición', estado='Activo', **extra)


@pytest.fixture(autouse=True)
def _media_temporal(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': settings.STORAGES['staticfiles'],
    }


@pytest.mark.django_db
class TestAnotarAlSubir:

    def test_subir_archivos_suma_su_tamano_sin_llamar_a_r2(self, empresa_factory):
        empresa = empresa_factory()
        with patch('core.almacenamiento._medir_en_storage') as r2:
            eq = _equipo(empresa, manual_pdf=_pdf('manual.pdf', 100))
            Calibracion.objects.create(equipo=eq, fecha_calibracion=date(2026, 5, 1), resultado='Aprobado',
                                       documento_calibracion=_pdf('cert.pdf', 50))
        r2.assert_not_called()
        assert uso_bytes(empresa) == 150 * 1024
        assert empresa.get_total_storage_used_mb() == round(150 / 1024, 2)

    def test_reemplazar_y_borrar(self, empresa_factory):
        empresa = empresa_factory()
        eq = _equipo(empresa, manual_pdf=_pdf('manual.pdf', 100))
        eq.manual_pdf = _pdf('manual2.pdf', 30)
        eq.save()
        assert uso_bytes(empresa) == 30 * 1024

        eq.manual_pdf = None
        eq.save()
        assert uso_bytes(empresa) == 0

    def test_borrar_el_equipo_borra_lo_de_sus_actividades(self, empresa_factory):
        empresa = empresa_factory()
        eq = _equipo(empresa, manual_pdf=_pdf('manual.pdf', 10))
        Calibracion.objects.create(equipo=eq, fecha_calibracion=date(2026, 5, 1), resultado='Aprobado',
                                   documento_calibracion=_pdf('cert.pdf', 20))
        eq.delete()
        assert uso_bytes(empresa) == 0
        assert not ArchivoMedido.objects.exists()

    def test_pdf_generado_se_mide_una_vez(self, empresa_factory):
        """Los PDF que genera la plataforma se guardan ya escritos: se miden una sola vez."""
        empresa = empresa_factory()
        eq = _equipo(empresa)
        cal = Calibracion.objects.create(equipo=eq, fecha_calibracion=date(2026, 5, 1), resultado='Aprobado')
        cal.confirmacion_metrologica_pdf.save('confirmacion.pdf', ContentFile(b'%PDF' + b'y' * 2044))
        assert uso_bytes(empresa) == 2048

        with patch('core.almacenamiento._medir_en_storage') as r2:
            cal.save()
            cal.save()
        r2.assert_not_called()

    def test_el_espacio_es_por_empresa_y_sigue_al_equipo(self, empresa_factory):
        e1, e2 = empresa_factory(), empresa_factory()
        eq = _equipo(e1, manual_pdf=_pdf('manual.pdf', 10))
        _equipo(e2, codigo='EQ-2', manual_pdf=_pdf('otro.pdf', 40))
        assert (uso_bytes(e1), uso_bytes(e2)) == (10 * 1024, 40 * 1024)

        Equipo.objects.filter(pk=eq.pk).update(empresa=e2)  # transferencia de sede
        assert (uso_bytes(e1), uso_bytes(e2)) == (0, 50 * 1024)

    def test_cuentan_tambien_documentos_externos_e_internos(self, empresa_factory):
        """Decisión 2026-12-09: todos los archivos cuentan para el límite del plan."""
        empresa = empresa_factory()
        eq = _equipo(empresa)
        Comprobacion.objects.create(equipo=eq, fecha_comprobacion=date(2026, 5, 1), resultado='Aprobado',
                                    responsable='T', documento_comprobacion=_pdf('comp.pdf', 5),
                                    documento_externo=_pdf('externo.pdf', 7))
        assert ArchivoMedido.objects.count() == 2
        assert uso_bytes(empresa) == 12 * 1024

    def test_error_al_anotar_no_rompe_el_guardado(self, empresa_factory):
        empresa = empresa_factory()
        with patch('core.almacenamiento.sincronizar', side_effect=RuntimeError('falla')):
            eq = _equipo(empresa, manual_pdf=_pdf('manual.pdf', 10))
        assert Equipo.objects.filter(pk=eq.pk).exists()


@pytest.mark.django_db
class TestMedirPendientes:

    def test_mide_archivos_viejos_y_borra_huerfanos(self, empresa_factory):
        empresa = empresa_factory()
        eq = _equipo(empresa, manual_pdf=_pdf('manual.pdf', 10))
        ArchivoMedido.objects.all().delete()  # como un archivo subido antes de este cambio
        ArchivoMedido.objects.create(modelo='calibracion', objeto_id=999999, campo='documento_calibracion',
                                     ruta='x.pdf', tamano_bytes=1, equipo=eq)

        r = medir_pendientes()

        assert r == {'medidos': 1, 'borrados': 1, 'completo': True}
        assert uso_bytes(empresa) == 10 * 1024
        assert medir_pendientes()['medidos'] == 0  # la segunda vez no hay nada que medir

    def test_se_corta_por_tiempo_y_sigue_despues(self, empresa_factory):
        empresa = empresa_factory()
        _equipo(empresa, 'A', manual_pdf=_pdf('a.pdf', 1))
        _equipo(empresa, 'B', manual_pdf=_pdf('b.pdf', 1))
        ArchivoMedido.objects.all().delete()

        with patch('core.almacenamiento.time.monotonic', side_effect=[0] + [1000] * 50):
            r = medir_pendientes(limite_segundos=90)
        assert r['completo'] is False

        assert medir_pendientes()['completo'] is True
        assert uso_bytes(empresa) == 2 * 1024

    def test_comando(self, empresa_factory):
        empresa = empresa_factory()
        _equipo(empresa, manual_pdf=_pdf('manual.pdf', 3))
        ArchivoMedido.objects.all().delete()
        call_command('medir_almacenamiento', '--limite-segundos', '90')
        assert uso_bytes(empresa) == 3 * 1024


@pytest.mark.django_db
class TestArchivosQueAntesNoSeContaban:
    """2026-12-10: procedimientos, bajas, préstamos y documentos generales no sumaban."""

    def test_procedimiento_cuenta_para_su_empresa(self, empresa_factory):
        from core.models import Procedimiento
        e1, e2 = empresa_factory(), empresa_factory()
        Procedimiento.objects.create(nombre='P', codigo='PR-1', empresa=e1, documento_pdf=_pdf('proc.pdf', 8))
        assert (uso_bytes(e1), uso_bytes(e2)) == (8 * 1024, 0)

    def test_baja_cuenta_por_el_equipo(self, empresa_factory):
        from core.models import BajaEquipo
        empresa = empresa_factory()
        eq = _equipo(empresa)
        BajaEquipo.objects.create(equipo=eq, razon_baja='Dañado', documento_baja=_pdf('baja.pdf', 6))
        assert uso_bytes(empresa) == 6 * 1024

    def test_documento_general_suma_su_tamano(self, empresa_factory):
        from core.models import Documento
        empresa = empresa_factory()
        Documento.objects.create(nombre_archivo='a.pdf', archivo_s3_path='pdfs/a.pdf',
                                 tamaño_archivo=5 * 1024, empresa=empresa)
        assert uso_bytes(empresa) == 5 * 1024

    def test_medir_pendientes_por_empresa_incluye_procedimientos(self, empresa_factory):
        from core.models import Procedimiento
        empresa = empresa_factory()
        Procedimiento.objects.create(nombre='P', codigo='PR-2', empresa=empresa, documento_pdf=_pdf('p.pdf', 4))
        ArchivoMedido.objects.all().delete()
        assert medir_pendientes(empresa=empresa)['medidos'] == 1
        assert uso_bytes(empresa) == 4 * 1024
