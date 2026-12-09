"""
Tamaño de cada archivo subido, guardado en la base de datos.

Antes, el espacio usado de una empresa se calculaba preguntándole a R2 el tamaño
de cada archivo, uno por uno (con tope de 15 s): el primer tablero de una empresa
de 300-500 equipos tardaba ~16 s y el número salía parcial (por debajo del real).
Ahora el tamaño se anota al subir el archivo y el espacio usado es una suma.
Ver core/almacenamiento.py.
"""
from django.db import models


class ArchivoMedido(models.Model):
    # 'empresa', 'equipo', 'calibracion', 'mantenimiento', 'comprobacion'
    modelo = models.CharField(max_length=30)
    objeto_id = models.PositiveBigIntegerField()
    campo = models.CharField(max_length=60)
    ruta = models.CharField(max_length=500)
    tamano_bytes = models.BigIntegerField(default=0)
    # Para sumar por empresa: los archivos de equipos y actividades van por el
    # equipo (si el equipo cambia de sede, su espacio cambia con él); el logo
    # va directo por la empresa.
    equipo = models.ForeignKey(
        'core.Equipo', null=True, blank=True, on_delete=models.CASCADE, related_name='+')
    empresa = models.ForeignKey(
        'core.Empresa', null=True, blank=True, on_delete=models.CASCADE, related_name='+')
    medido_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Archivo medido'
        verbose_name_plural = 'Archivos medidos'
        constraints = [
            models.UniqueConstraint(fields=['modelo', 'objeto_id', 'campo'], name='archivo_medido_unico'),
        ]
        indexes = [models.Index(fields=['modelo', 'objeto_id'])]

    def __str__(self):
        return f'{self.modelo}:{self.objeto_id}:{self.campo} ({self.tamano_bytes} B)'
