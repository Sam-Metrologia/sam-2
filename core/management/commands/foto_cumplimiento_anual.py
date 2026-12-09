"""
Toma la foto del cumplimiento anual de todas las empresas activas.

- Febrero a diciembre: guarda el programa del año en curso con su estado.
- Enero: actualiza el cierre del año anterior (lo registrado tarde cuenta
  como realizado hasta el 31 de enero; lo pendiente queda No Cumplido).
- --anio YYYY: fuerza la foto de ese año con los datos actuales.

Lo corre GitHub Actions (cumplimiento-anual.yml) del 28 al 31 de diciembre y
todo enero, para no depender de que alguien abra el dashboard.
"""
from datetime import date

from django.core.management.base import BaseCommand

from core.cumplimiento_anual import cerrar_anio_anterior, tomar_foto_desde_datos
from core.models import Empresa


class Command(BaseCommand):
    help = 'Guarda la foto del cumplimiento anual (tortas + detalle) de cada empresa'

    def add_arguments(self, parser):
        parser.add_argument('--anio', type=int, help='Año a fotografiar con los datos actuales')

    def handle(self, *args, **options):
        hoy = date.today()
        anio = options.get('anio')
        ok = errores = 0
        for empresa in Empresa.objects.filter(is_deleted=False).order_by('id'):
            try:
                if anio:
                    tomar_foto_desde_datos(empresa, anio, hoy)
                elif hoy.month == 1:
                    cerrar_anio_anterior(empresa, hoy)
                else:
                    tomar_foto_desde_datos(empresa, hoy.year, hoy)
                ok += 1
            except Exception as e:
                errores += 1
                self.stderr.write(f'Empresa {empresa.id}: {e}')
        self.stdout.write(f'Cumplimiento anual: {ok} empresas OK, {errores} con error')
