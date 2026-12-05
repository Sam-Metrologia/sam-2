"""
Stats pre-computadas del dashboard (campos stats_* de Empresa).

Desde 2026-12-05 las señales ya NO recalculan: solo marcan las stats como
desactualizadas (stats_fecha_calculo = None). Recalcular lee todas las
actividades de la empresa (~1 s de CPU con 1.600 equipos) y una sola
calibración disparaba varios recálculos seguidos; en la prueba de carga
(20 usuarios, 1.600 equipos) eso subía "subir certificado" a 11 s promedio.
El dashboard recalcula una vez en la siguiente visita, con un candado para
que varios usuarios no recalculen al mismo tiempo.
"""
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.urls import reverse

from core.models import Empresa, Equipo, Calibracion, Mantenimiento, Comprobacion
from tests.factories import UserFactory


def _make_equipo(empresa, estado='Activo'):
    return Equipo.objects.create(
        empresa=empresa,
        codigo_interno=f'EQ-{Equipo.objects.count() + 1:04d}',
        nombre='Equipo Test',
        tipo_equipo='Equipo de Medición',
        estado=estado,
    )


def _fresca(empresa):
    """Deja las stats calculadas hoy, como después de una visita al dashboard."""
    empresa.recalcular_stats_dashboard()
    empresa.refresh_from_db()
    assert empresa.stats_fecha_calculo == date.today()


def _assert_desactualizada(empresa):
    empresa.refresh_from_db()
    assert empresa.stats_fecha_calculo is None


@pytest.mark.django_db
@pytest.mark.unit
class TestSenalesMarcanStatsDesactualizadas:

    def test_crear_y_eliminar_equipo(self, empresa_factory):
        empresa = empresa_factory()
        _fresca(empresa)
        equipo = _make_equipo(empresa)
        _assert_desactualizada(empresa)

        _fresca(empresa)
        equipo.delete()
        _assert_desactualizada(empresa)

    def test_crear_y_eliminar_calibracion(self, empresa_factory):
        empresa = empresa_factory()
        equipo = _make_equipo(empresa)
        _fresca(empresa)
        cal = Calibracion.objects.create(equipo=equipo, fecha_calibracion=date.today(), resultado='Aprobado')
        _assert_desactualizada(empresa)

        _fresca(empresa)
        cal.delete()
        _assert_desactualizada(empresa)

    def test_crear_y_eliminar_mantenimiento(self, empresa_factory):
        empresa = empresa_factory()
        equipo = _make_equipo(empresa)
        _fresca(empresa)
        mant = Mantenimiento.objects.create(equipo=equipo, fecha_mantenimiento=date.today(),
                                            tipo_mantenimiento='Preventivo', responsable='Técnico')
        _assert_desactualizada(empresa)

        _fresca(empresa)
        mant.delete()
        _assert_desactualizada(empresa)

    def test_crear_y_eliminar_comprobacion(self, empresa_factory):
        empresa = empresa_factory()
        equipo = _make_equipo(empresa)
        _fresca(empresa)
        comp = Comprobacion.objects.create(equipo=equipo, fecha_comprobacion=date.today(),
                                           resultado='Aprobado', responsable='Técnico')
        _assert_desactualizada(empresa)

        _fresca(empresa)
        comp.delete()
        _assert_desactualizada(empresa)

    def test_guardar_calibracion_no_recalcula(self, empresa_factory):
        """El punto del cambio: guardar no debe hacer el cálculo pesado."""
        empresa = empresa_factory()
        equipo = _make_equipo(empresa)
        with patch.object(Empresa, 'recalcular_stats_dashboard') as recalcular:
            Calibracion.objects.create(equipo=equipo, fecha_calibracion=date.today(), resultado='Aprobado')
            equipo.save()
        recalcular.assert_not_called()

    def test_error_al_marcar_no_rompe_el_guardado(self, empresa_factory, monkeypatch):
        empresa = empresa_factory()

        def _raise(*a, **kw):
            raise RuntimeError("Error simulado")

        monkeypatch.setattr(Empresa, 'marcar_stats_desactualizadas', _raise)
        equipo = _make_equipo(empresa)
        assert Equipo.objects.filter(pk=equipo.pk).exists()


@pytest.mark.django_db
class TestDashboardRecalculaUnaVez:

    def _visitar(self, client, empresa):
        cache.clear()
        client.force_login(UserFactory(empresa=empresa, rol_usuario='GERENCIA'))
        return client.get(reverse('core:dashboard'))

    def test_stats_desactualizadas_se_recalculan_en_la_visita(self, client, empresa_factory):
        empresa = empresa_factory()
        _make_equipo(empresa)
        _make_equipo(empresa, estado='Inactivo')
        _assert_desactualizada(empresa)

        response = self._visitar(client, empresa)

        assert response.status_code == 200
        empresa.refresh_from_db()
        assert empresa.stats_fecha_calculo == date.today()
        assert (empresa.stats_total_equipos, empresa.stats_equipos_activos) == (2, 1)
        assert response.context['total_equipos'] == 2

    def test_stats_de_ayer_se_recalculan(self, client, empresa_factory):
        """Reemplaza el recálculo diario (que no estaba programado en producción)."""
        empresa = empresa_factory()
        _make_equipo(empresa)
        _fresca(empresa)
        Empresa.objects.filter(pk=empresa.pk).update(stats_fecha_calculo=date.today() - timedelta(days=1))

        self._visitar(client, empresa)

        empresa.refresh_from_db()
        assert empresa.stats_fecha_calculo == date.today()

    def test_stats_de_hoy_no_se_recalculan(self, client, empresa_factory):
        empresa = empresa_factory()
        _make_equipo(empresa)
        _fresca(empresa)
        with patch.object(Empresa, 'recalcular_stats_dashboard') as recalcular:
            self._visitar(client, empresa)
        recalcular.assert_not_called()

    def test_si_otro_usuario_ya_recalcula_no_se_repite(self, client, empresa_factory):
        """Con el candado tomado, la visita usa el cálculo completo (mismos números)."""
        empresa = empresa_factory()
        _make_equipo(empresa)
        _make_equipo(empresa)
        _assert_desactualizada(empresa)
        cache.clear()
        cache.add(f"stats_recalc_lock_{empresa.id}", 1, 120)
        client.force_login(UserFactory(empresa=empresa, rol_usuario='GERENCIA'))

        with patch.object(Empresa, 'recalcular_stats_dashboard') as recalcular:
            response = client.get(reverse('core:dashboard'))

        recalcular.assert_not_called()
        assert response.status_code == 200
        assert response.context['total_equipos'] == 2
