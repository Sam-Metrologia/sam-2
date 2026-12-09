"""
Anota el tamaño de los archivos que aún no están medidos (o que cambiaron) y
borra anotaciones de objetos que ya no existen. Ver core/almacenamiento.py.

Se puede cortar por tiempo (--limite-segundos) y continuar en la siguiente
corrida: solo vuelve a preguntarle a R2 por lo que falte. Lo corre GitHub
Actions a diario (medir-almacenamiento.yml).
"""
from django.core.management.base import BaseCommand

from core.almacenamiento import medir_pendientes
from core.models import Empresa


class Command(BaseCommand):
    help = 'Mide en R2 los archivos sin tamaño anotado (espacio usado por empresa)'

    def add_arguments(self, parser):
        parser.add_argument('--limite-segundos', type=int, default=None)
        parser.add_argument('--empresa', type=int, default=None, help='Solo esta empresa (id)')

    def handle(self, *args, **options):
        empresa = None
        if options.get('empresa'):
            empresa = Empresa.objects.get(pk=options['empresa'])
        r = medir_pendientes(limite_segundos=options.get('limite_segundos'), empresa=empresa)
        estado = 'completo' if r['completo'] else 'incompleto (sigue en la próxima corrida)'
        self.stdout.write(
            f"Almacenamiento: {r['medidos']} objetos medidos, {r['borrados']} anotaciones "
            f"huérfanas borradas, {estado}")
