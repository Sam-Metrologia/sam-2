"""
Histórico del cumplimiento anual (tortas + detalle) — pedido 2026-12-09.

El programa de un año no se puede recalcular después (sale de la última
actividad de cada equipo), por eso se guarda una foto por empresa y año.
"""
from datetime import date

import pytest
from django.core.management import call_command
from django.urls import reverse

from core.cumplimiento_anual import (
    actualizar_cierre, anios_disponibles, cerrar_anio_anterior, datos_tortas,
    tomar_foto_desde_datos,
)
from core.models import Calibracion, CumplimientoAnual, Empresa, Equipo, Mantenimiento
from core.views.dashboard import get_projected_activities_for_year
from tests.factories import UserFactory


def _equipo(empresa, codigo='EQ-1', **extra):
    datos = dict(
        empresa=empresa, codigo_interno=codigo, nombre=f'Equipo {codigo}',
        tipo_equipo='Equipo de Medición', estado='Activo',
        fecha_adquisicion=date(2024, 3, 10), frecuencia_calibracion_meses=12,
    )
    datos.update(extra)
    return Equipo.objects.create(**datos)


def _cal(equipo, fecha):
    return Calibracion.objects.create(equipo=equipo, fecha_calibracion=fecha, resultado='Aprobado')


def _estados(foto, tipo='calibracion'):
    return {(i['codigo'], i['fecha_programada']): i['status'] for i in foto.items(tipo)}


@pytest.mark.django_db
class TestFoto:

    def test_la_foto_sobrevive_a_las_actividades_del_anio_siguiente(self, empresa_factory):
        """El motivo de todo: recalcular 2026 en 2027 pierde el programa; la foto no."""
        empresa = empresa_factory()
        eq = _equipo(empresa)
        _cal(eq, date(2025, 3, 10))
        _cal(eq, date(2026, 3, 15))
        foto = tomar_foto_desde_datos(empresa, 2026, hoy=date(2026, 12, 20))
        assert _estados(foto) == {('EQ-1', '2026-03-15'): 'Realizado'}

        _cal(eq, date(2027, 3, 20))
        recalculado = get_projected_activities_for_year(
            Equipo.objects.filter(pk=eq.pk), 'calibracion', 2026, date(2027, 4, 1))
        assert recalculado == []  # sin la foto, 2026 quedaría vacío

        foto.refresh_from_db()
        assert _estados(foto) == {('EQ-1', '2026-03-15'): 'Realizado'}

    def test_el_recalculo_de_stats_guarda_la_foto_del_anio(self, empresa_factory):
        empresa = empresa_factory()
        eq = _equipo(empresa, fecha_adquisicion=date(2020, 1, 5))
        _cal(eq, date(date.today().year - 1, 1, 5))
        empresa.recalcular_stats_dashboard()
        empresa.refresh_from_db()

        foto = CumplimientoAnual.objects.get(empresa=empresa, anio=date.today().year)
        compliance = empresa.stats_compliance_calibracion
        conteo = datos_tortas(foto)['cal']
        assert conteo['cal_total_programmed_anual'] == sum(compliance.values())
        assert conteo['cal_realized_anual'] == compliance['realizadas']

    def test_mantenimientos_por_tipo(self, empresa_factory):
        empresa = empresa_factory()
        eq = _equipo(empresa, frecuencia_mantenimiento_meses=6)
        for mes, tipo in [(2, 'Preventivo'), (5, 'Preventivo'), (7, 'Correctivo')]:
            Mantenimiento.objects.create(equipo=eq, fecha_mantenimiento=date(2026, mes, 1),
                                         tipo_mantenimiento=tipo, responsable='T')
        foto = tomar_foto_desde_datos(empresa, 2026, hoy=date(2026, 12, 20))
        assert foto.mantenimientos_por_tipo == {'Preventivo': 2, 'Correctivo': 1}


@pytest.mark.django_db
class TestCierreEnEnero:

    def _foto_con_pendiente(self, empresa_factory):
        """Equipo con calibración programada para diciembre 2026, aún sin hacer."""
        empresa = empresa_factory()
        eq = _equipo(empresa)
        _cal(eq, date(2025, 12, 10))
        foto = tomar_foto_desde_datos(empresa, 2026, hoy=date(2026, 12, 5))
        assert _estados(foto) == {('EQ-1', '2026-12-10'): 'Pendiente/Programado'}
        return empresa, eq, foto

    def test_lo_registrado_tarde_en_enero_cuenta_como_realizado(self, empresa_factory):
        empresa, eq, foto = self._foto_con_pendiente(empresa_factory)
        _cal(eq, date(2026, 12, 18))  # hecho en diciembre, subido en enero
        actualizar_cierre(foto, hoy=date(2027, 1, 20))
        foto.refresh_from_db()
        assert _estados(foto) == {('EQ-1', '2026-12-10'): 'Realizado'}

    def test_lo_que_no_se_hizo_queda_no_cumplido(self, empresa_factory):
        empresa, eq, foto = self._foto_con_pendiente(empresa_factory)
        actualizar_cierre(foto, hoy=date(2027, 1, 5))
        foto.refresh_from_db()
        item = foto.items('calibracion')[0]
        assert item['status'] == 'No Cumplido'
        assert item['justificacion']  # trae las observaciones del equipo o el texto por defecto

    def test_despues_del_31_de_enero_queda_congelado(self, empresa_factory):
        empresa, eq, foto = self._foto_con_pendiente(empresa_factory)
        _cal(eq, date(2026, 12, 18))
        actualizar_cierre(foto, hoy=date(2027, 2, 1))
        foto.refresh_from_db()
        assert _estados(foto) == {('EQ-1', '2026-12-10'): 'No Cumplido'}

    def test_sin_foto_en_enero_se_reconstruye(self, empresa_factory):
        empresa = empresa_factory()
        eq = _equipo(empresa)
        _cal(eq, date(2026, 5, 2))
        foto = cerrar_anio_anterior(empresa, hoy=date(2027, 1, 3))
        assert _estados(foto) == {('EQ-1', '2026-05-02'): 'Realizado'}
        assert cerrar_anio_anterior(empresa, hoy=date(2027, 2, 3)) is None


def _foto_anio_pasado(empresa):
    anio = date.today().year - 1
    items = [
        {'equipo_id': 1, 'codigo': 'A', 'nombre': 'Balanza', 'estado_equipo': 'Activo',
         'fecha_programada': f'{anio}-03-01', 'status': 'Realizado', 'justificacion': ''},
        {'equipo_id': 2, 'codigo': 'B', 'nombre': 'Termómetro', 'estado_equipo': 'Activo',
         'fecha_programada': f'{anio}-05-01', 'status': 'No Cumplido', 'justificacion': 'Sin presupuesto'},
    ]
    return CumplimientoAnual.objects.create(
        empresa=empresa, anio=anio, detalle={'calibracion': items},
        mantenimientos_por_tipo={'Preventivo': 4},
    )


@pytest.mark.django_db
class TestPantalla:

    def test_api_devuelve_las_tortas_del_anio(self, client, empresa_factory):
        empresa = empresa_factory()
        foto = _foto_anio_pasado(empresa)
        client.force_login(UserFactory(empresa=empresa, rol_usuario='GERENCIA'))

        resp = client.get(reverse('core:cumplimiento_anio') + f'?anio={foto.anio}')

        assert resp.status_code == 200
        d = resp.json()
        assert d['cal']['cal_total_programmed_anual'] == 2
        assert d['cal']['cal_realized_anual'] == 1
        assert d['cal']['cal_no_cumplido_anual'] == 1
        assert d['mant_tipo'] == {'labels': ['Preventivo'], 'data': [4]}

    def test_no_se_ve_el_historico_de_otra_empresa(self, client, empresa_factory):
        foto = _foto_anio_pasado(empresa_factory())
        client.force_login(UserFactory(empresa=empresa_factory(), rol_usuario='GERENCIA'))
        resp = client.get(reverse('core:cumplimiento_anio') + f'?anio={foto.anio}')
        assert resp.status_code == 404

    def test_anio_actual_o_invalido(self, client, empresa_factory):
        empresa = empresa_factory()
        client.force_login(UserFactory(empresa=empresa, rol_usuario='GERENCIA'))
        url = reverse('core:cumplimiento_anio')
        assert client.get(url + f'?anio={date.today().year}').status_code == 404
        assert client.get(url + '?anio=abc').status_code == 400

    def test_superusuario_necesita_elegir_empresa(self, client, empresa_factory):
        empresa = empresa_factory()
        foto = _foto_anio_pasado(empresa)
        client.force_login(UserFactory(is_superuser=True, is_staff=True, empresa=None))
        url = reverse('core:cumplimiento_anio') + f'?anio={foto.anio}'
        assert client.get(url).status_code == 400
        assert client.get(url + f'&empresa_id={empresa.id}').status_code == 200

    def test_detalle_de_la_torta_del_anio(self, client, empresa_factory):
        empresa = empresa_factory()
        foto = _foto_anio_pasado(empresa)
        client.force_login(UserFactory(empresa=empresa, rol_usuario='GERENCIA'))

        resp = client.get(reverse('core:get_chart_details'), {
            'chart_type': 'pie', 'activity_type': 'calibracion',
            'status': 'No Cumplidas', 'anio': foto.anio,
        })

        filas = resp.json()['data']
        assert [(f['codigo'], f['justificacion']) for f in filas] == [('B', 'Sin presupuesto')]
        assert filas[0]['fecha_programada'] == f'01/05/{foto.anio}'

    def test_selector_de_anio_en_el_dashboard(self, client, empresa_factory):
        empresa = empresa_factory()
        foto = _foto_anio_pasado(empresa)
        client.force_login(UserFactory(empresa=empresa, rol_usuario='GERENCIA'))

        resp = client.get(reverse('core:dashboard'))

        assert resp.context['anios_historico'] == [foto.anio]
        assert 'id="filtro-anio"' in resp.content.decode()
        assert anios_disponibles(empresa_factory()) == []


@pytest.mark.django_db
def test_comando_toma_la_foto_de_todas_las_empresas(empresa_factory):
    e1, e2 = empresa_factory(), empresa_factory()
    _equipo(e1, 'A')
    _equipo(e2, 'B')
    call_command('foto_cumplimiento_anual', '--anio', '2026')
    assert set(CumplimientoAnual.objects.filter(anio=2026).values_list('empresa_id', flat=True)) >= {e1.id, e2.id}
