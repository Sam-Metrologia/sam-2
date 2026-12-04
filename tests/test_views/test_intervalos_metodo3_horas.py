"""
Regresión: método 3 de intervalos (tiempo en uso) entrega el intervalo en HORAS,
pero generar_pdf_intervalos lo guardaba como MESES en
Equipo.frecuencia_calibracion_meses (DecimalField max_digits=5). En producción
(PostgreSQL) 5740 "meses" desbordaba el campo → error 500 al generar el PDF
(2026-12-04, equipo DEMO-FMT-04).

Ahora: horas / horas_promedio_mes, redondeado hacia abajo; y cualquier
intervalo fuera de rango responde 400 con mensaje claro (no 500).
"""
import json
from datetime import date, timedelta
from unittest.mock import patch, MagicMock

import pytest
from dateutil.relativedelta import relativedelta
from django.test import Client
from django.urls import reverse

from core.models import Calibracion, Proveedor
from tests.test_views.test_confirmacion_coverage import _make_empresa, _make_user, _make_equipo

# Datos como los que mandó la pantalla en el error real de producción
DATOS_BASE = {
    "formato": {"codigo": "SAM-INT-001", "version": "01", "fecha": "2026-12-04"},
    "equipo": {"nombre": "Termohigrómetro", "codigo_interno": "M3H-001", "numero_serie": "S-1",
               "marca": "Marca", "modelo": "TH-10", "fecha_analisis": "2026-12-04", "unidad": "°C"},
    "emp": "0.5", "emp_unidad": "°C", "emp_abs": "0.5",
    "justificacion": "Prueba", "responsable": "Tecnico",
    "manual_intervalo": "12", "manual_justificacion": "",
    "metodo1a_E": "2", "metodo1a_F": "2", "metodo1a_U": "2", "metodo1a_ic_total": "6", "metodo1a_intervalo": "12",
    "metodo1b_intervalo_actual": "", "metodo1b_error": "0.0", "metodo1b_emp_usado": "8",
    "metodo1b_emp_unidad_usado": "%", "metodo1b_porcentaje_emp": "0.0%",
    "metodo1b_decision": "Aumentar intervalo", "metodo1b_nuevo_intervalo": "15",
    "metodo2_fecha_anterior": "", "metodo2_fecha_actual": "2026-12-04", "metodo2_desv_anterior": "",
    "metodo2_desv_actual": "", "metodo2_tiempo": "-", "metodo2_deriva": "-", "metodo2_intervalo": "12",
    "metodo3_horas_anterior": "2900", "metodo3_horas_actual": "8650", "metodo3_desv_anterior": "-0.15",
    "metodo3_desv_actual": "0.33", "metodo3_horas_mes": "478.2", "metodo3_deriva": "0.000083",
    "metodo3_intervalo": "5990",
}


@pytest.mark.django_db
class TestIntervalosMetodo3Horas:

    def setup_method(self):
        self.empresa = _make_empresa('m3h')
        self.user = _make_user(self.empresa, username='m3h_user')
        self.equipo = _make_equipo(self.empresa, codigo='M3H-001')
        proveedor, _ = Proveedor.objects.get_or_create(
            nombre_empresa='Lab M3H', empresa=self.empresa,
            defaults={'correo_electronico': 'lab@m3h.com', 'tipo_servicio': 'Calibración'},
        )
        self.fecha_cal = date.today() - timedelta(days=10)
        self.cal = Calibracion.objects.create(
            equipo=self.equipo, fecha_calibracion=self.fecha_cal, proveedor=proveedor,
            numero_certificado='CERT-M3H-001', resultado='Aprobado',
        )
        self.equipo.refresh_from_db()
        self.frecuencia_original = self.equipo.frecuencia_calibracion_meses
        self.client = Client()
        self.client.force_login(self.user)
        self.url = reverse('core:generar_pdf_intervalos', kwargs={'equipo_id': self.equipo.pk})

    def _post(self, datos):
        mock_pdf = MagicMock()
        mock_pdf.write_pdf.return_value = b'%PDF-1.4 fake'
        with patch('weasyprint.HTML', return_value=mock_pdf):
            return self.client.post(
                f'{self.url}?calibracion_id={self.cal.pk}',
                data={'datos_intervalos': json.dumps({**DATOS_BASE, **datos})},
            )

    def test_metodo3_convierte_horas_a_meses(self):
        """5740 h con 478,2 h/mes = 12,003 → 12 meses (no 5740 meses)."""
        response = self._post({
            'metodo_seleccionado': 'metodo3',
            'intervalo_definitivo': '5740',
            'metodo3_horas_mes': '478.2',
        })
        assert response.status_code == 200, response.content
        self.equipo.refresh_from_db()
        self.cal.refresh_from_db()
        assert float(self.equipo.frecuencia_calibracion_meses) == 12
        assert float(self.cal.frecuencia_calibracion_meses) == 12
        assert self.equipo.proxima_calibracion == self.fecha_cal + relativedelta(months=12)
        # Se conservan las horas para el PDF y se agrega la equivalencia
        assert self.cal.intervalos_calibracion_datos['intervalo_definitivo'] == '5740'
        assert self.cal.intervalos_calibracion_datos['intervalo_equivalente_meses'] == 12

    def test_metodo3_redondea_hacia_abajo(self):
        """5990 h / 478,2 h/mes = 12,53 → 12 meses (conservador)."""
        response = self._post({
            'metodo_seleccionado': 'metodo3',
            'intervalo_definitivo': '5990',
            'metodo3_horas_mes': '478.2',
        })
        assert response.status_code == 200, response.content
        self.equipo.refresh_from_db()
        assert float(self.equipo.frecuencia_calibracion_meses) == 12

    def test_metodo3_sin_horas_mes_responde_400(self):
        response = self._post({
            'metodo_seleccionado': 'metodo3',
            'intervalo_definitivo': '5740',
            'metodo3_horas_mes': '',
        })
        assert response.status_code == 400
        assert 'horas por mes' in json.loads(response.content)['message']
        self.equipo.refresh_from_db()
        assert self.equipo.frecuencia_calibracion_meses == self.frecuencia_original

    def test_intervalo_fuera_de_rango_responde_400_y_no_cambia_equipo(self):
        """Un intervalo que no cabe en el campo (máx. 999,99) no debe dar 500."""
        response = self._post({
            'metodo_seleccionado': 'manual',
            'intervalo_definitivo': '5740',
        })
        assert response.status_code == 400
        assert 'fuera de rango' in json.loads(response.content)['message']
        self.equipo.refresh_from_db()
        assert self.equipo.frecuencia_calibracion_meses == self.frecuencia_original

    def test_metodo_en_meses_sigue_igual(self):
        response = self._post({
            'metodo_seleccionado': 'metodo2',
            'intervalo_definitivo': '18',
        })
        assert response.status_code == 200, response.content
        self.equipo.refresh_from_db()
        assert float(self.equipo.frecuencia_calibracion_meses) == 18
        assert self.equipo.proxima_calibracion == self.fecha_cal + relativedelta(months=18)
