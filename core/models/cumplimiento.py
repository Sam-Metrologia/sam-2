"""
Histórico del cumplimiento anual (tortas del dashboard + detalle por equipo).

El programa de un año NO se puede recalcular después: se arma desde la última
actividad de cada equipo, así que una calibración de 2027 cambia (o borra) el
programa de 2026. Por eso se guarda una "foto" por empresa y año:

- Durante el año, cada recálculo de stats del dashboard la actualiza.
- Del 1 al 31 de enero del año siguiente ya no se reprograma, pero lo realizado
  se sigue actualizando (certificados de diciembre que se suben en enero).
- Desde el 1 de febrero queda congelada.
"""
from datetime import date

from django.db import models


TIPOS = ('calibracion', 'mantenimiento', 'comprobacion')


def fecha_limite_correccion(anio):
    """Último día en que lo realizado del año `anio` se puede seguir actualizando."""
    return date(anio + 1, 1, 31)


class CumplimientoAnual(models.Model):
    empresa = models.ForeignKey(
        'core.Empresa', on_delete=models.CASCADE, related_name='cumplimientos_anuales')
    anio = models.PositiveIntegerField()
    # {'calibracion': [item, ...], 'mantenimiento': [...], 'comprobacion': [...]}
    # item = {equipo_id, codigo, nombre, estado_equipo, fecha_programada (ISO),
    #         status, justificacion}
    detalle = models.JSONField(default=dict)
    # {'Preventivo': 12, 'Correctivo': 3, ...} mantenimientos realizados en el año
    mantenimientos_por_tipo = models.JSONField(default=dict)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Cumplimiento anual'
        verbose_name_plural = 'Cumplimientos anuales'
        constraints = [
            models.UniqueConstraint(fields=['empresa', 'anio'], name='cumplimiento_anual_unico'),
        ]
        ordering = ['-anio']

    def __str__(self):
        return f'{self.empresa} - {self.anio}'

    @property
    def congelado(self):
        return date.today() > fecha_limite_correccion(self.anio)

    def items(self, tipo):
        return self.detalle.get(tipo, [])
