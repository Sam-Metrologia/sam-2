"""
EMP de la hoja de vida en intervalos (métodos 2 y 3 a mano) y en comprobaciones.

Antes los métodos 2 y 3 usaban el número del EMP tal cual ("5 %" -> 5 unidades) y la
comprobación no conocía "% del punto máximo".
"""
from types import SimpleNamespace

from core.views.confirmacion import _emp_absoluto_referencia
from core.views.comprobacion import _emp_hoja_vida_para_comprobacion


def _equipo(emp, rango=''):
    return SimpleNamespace(error_maximo_permisible=emp, rango_medida=rango)


PUNTOS = [{'nominal': 10.0}, {'nominal': 25.0}, {'nominal': 50.0}]


class TestEmpAbsolutoReferenciaIntervalos:
    def test_punto_maximo_usa_el_punto_mas_alto(self):
        valor, nota = _emp_absoluto_referencia(_equipo('5 % del punto máximo'), PUNTOS)
        assert valor == 2.5  # 5 % de 50, no 5 unidades
        assert 'punto máximo' in nota

    def test_punto_maximo_sin_confirmacion_lo_escribe_el_usuario(self):
        valor, _ = _emp_absoluto_referencia(_equipo('5 % del punto máximo'), [])
        assert valor is None

    def test_fondo_escala_usa_el_rango(self):
        valor, _ = _emp_absoluto_referencia(_equipo('2 % del fondo de escala', rango='0 a 200 g'), PUNTOS)
        assert valor == 4.0

    def test_absoluto_se_usa_tal_cual(self):
        valor, _ = _emp_absoluto_referencia(_equipo('0,5 g'), PUNTOS)
        assert valor == 0.5

    def test_porcentaje_de_cada_lectura_no_inventa_valor(self):
        valor, _ = _emp_absoluto_referencia(_equipo('5 %'), PUNTOS)
        assert valor is None

    def test_sin_emp(self):
        valor, _ = _emp_absoluto_referencia(_equipo(''), PUNTOS)
        assert valor is None


class TestEmpHojaVidaComprobacion:
    def test_punto_maximo_toma_el_maximo_calibrado_por_variable(self):
        datos = {'magnitudes': [
            {'nombre': 'Masa', 'puntos_medicion': [{'nominal': 100.0}, {'nominal': 2000.0}]},
            {'nombre': 'Temperatura', 'puntos_medicion': [{'nominal': 20.0}, {'nominal': 40.0}]},
        ]}
        info = _emp_hoja_vida_para_comprobacion(_equipo('5 % del punto máximo'), datos)
        assert info['modo'] == '%max'
        assert info['valor'] == 5.0
        assert info['max_por_variable'] == {'Masa': 2000.0, 'Temperatura': 40.0}
        assert info['max_unico'] is None  # varias variables: no se mezcla

    def test_una_variable_v1(self):
        info = _emp_hoja_vida_para_comprobacion(
            _equipo('5 % del punto máximo'), {'puntos_medicion': PUNTOS})
        assert info['max_unico'] == 50.0

    def test_sin_confirmacion(self):
        info = _emp_hoja_vida_para_comprobacion(_equipo('5 % del punto máximo'), None)
        assert info['max_unico'] is None and info['max_por_variable'] == {}

    def test_porcentaje_y_absoluto(self):
        assert _emp_hoja_vida_para_comprobacion(_equipo('5 %'), None)['modo'] == '%'
        assert _emp_hoja_vida_para_comprobacion(_equipo('0,5 g'), None)['modo'] == 'abs'

    def test_sin_emp_no_precarga(self):
        assert _emp_hoja_vida_para_comprobacion(_equipo(''), None) is None
