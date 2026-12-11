"""
Espacio usado por empresa a partir del tamaño anotado de cada archivo
(modelo ArchivoMedido), sin preguntarle a R2 en cada visita.

- Al subir un archivo, su tamaño ya se conoce (está en memoria): se anota en
  pre_save/post_save sin ninguna llamada a R2.
- Si un archivo llega por otro camino (PDF generado y guardado en el storage,
  cambio con queryset.update, etc.), se mide una vez con R2 (head_object).
- Al borrar el objeto o vaciar el campo, se borra la anotación.
- medir_pendientes() recorre todo y corrige lo que falte o haya cambiado; lo
  corre el comando medir_almacenamiento (una vez al desplegar para los archivos
  viejos, y luego a diario como red de seguridad).
"""
import logging
import time

from django.core.files.storage import default_storage
from django.db.models import Q, Sum
from django.db.models.signals import post_delete, post_save, pre_save

from .models import (BajaEquipo, Calibracion, Comprobacion, Empresa, Equipo,
                     Mantenimiento, PrestamoEquipo, Procedimiento)
from .models.almacenamiento import ArchivoMedido

logger = logging.getLogger(__name__)

# Campos de archivo que se miden (todos los de estos modelos).
CAMPOS = {
    Empresa: ('logo_empresa',),
    Equipo: ('archivo_compra_pdf', 'ficha_tecnica_pdf', 'manual_pdf',
             'otros_documentos_pdf', 'imagen_equipo'),
    Calibracion: ('documento_calibracion', 'confirmacion_metrologica_pdf',
                  'intervalos_calibracion_pdf'),
    Mantenimiento: ('documento_mantenimiento', 'documento_externo', 'documento_interno'),
    Comprobacion: ('documento_comprobacion', 'comprobacion_pdf',
                   'documento_externo', 'documento_interno'),
    # 2026-12-10: antes no se medían (el espacio de cada empresa salía por debajo del real).
    Procedimiento: ('documento_pdf',),
    BajaEquipo: ('documento_baja',),
    PrestamoEquipo: ('documento_prestamo', 'documento_devolucion'),
}
NOMBRE_MODELO = {
    Empresa: 'empresa', Equipo: 'equipo', Calibracion: 'calibracion',
    Mantenimiento: 'mantenimiento', Comprobacion: 'comprobacion',
    Procedimiento: 'procedimiento', BajaEquipo: 'baja', PrestamoEquipo: 'prestamo',
}

# Modelos que cuelgan directo de la empresa (no de un equipo).
DE_EMPRESA = (Procedimiento,)

# Los que cuentan para el límite del plan: todos los medidos (decisión de Duvan
# 2026-12-09; antes no contaban los documentos externos/internos de
# mantenimientos y comprobaciones ni el PDF de comprobación).
CONTADOS = {NOMBRE_MODELO[clase]: campos for clase, campos in CAMPOS.items()}

_ATRIBUTO_TAMANOS = '_sam_tamanos_archivos'


def _equipo_id(instance):
    if isinstance(instance, Equipo):
        return instance.pk
    return getattr(instance, 'equipo_id', None)


def _medir_en_storage(ruta):
    try:
        return default_storage.size(ruta)
    except Exception as e:
        logger.warning(f"No se pudo medir el archivo '{ruta}': {e}")
        return 0


def sincronizar(instance, tamanos=None):
    """Deja ArchivoMedido igual a los archivos actuales de `instance`."""
    modelo = NOMBRE_MODELO[type(instance)]
    campos = CAMPOS[type(instance)]
    tamanos = tamanos or {}
    existentes = {a.campo: a for a in ArchivoMedido.objects.filter(modelo=modelo, objeto_id=instance.pk)}
    es_empresa = isinstance(instance, Empresa)
    if es_empresa:
        equipo_id, empresa_id = None, instance.pk
    elif isinstance(instance, DE_EMPRESA):
        equipo_id, empresa_id = None, instance.empresa_id
    else:
        equipo_id, empresa_id = _equipo_id(instance), None

    for campo in campos:
        archivo = getattr(instance, campo, None)
        ruta = archivo.name if archivo else ''
        actual = existentes.get(campo)
        if not ruta:
            if actual:
                actual.delete()
            continue
        if actual and actual.ruta == ruta:
            continue
        tamano = tamanos.get(campo)
        if tamano is None:
            tamano = _medir_en_storage(ruta)
        ArchivoMedido.objects.update_or_create(
            modelo=modelo, objeto_id=instance.pk, campo=campo,
            defaults={
                'ruta': ruta,
                'tamano_bytes': tamano,
                'equipo_id': equipo_id,
                'empresa_id': empresa_id,
            },
        )


def _antes_de_guardar(sender, instance, **kwargs):
    """Toma el tamaño de los archivos recién subidos (aún en memoria, sin R2)."""
    tamanos = {}
    for campo in CAMPOS[sender]:
        archivo = getattr(instance, campo, None)
        if archivo and archivo.name and not getattr(archivo, '_committed', True):
            try:
                tamanos[campo] = archivo.size
            except Exception:
                pass
    setattr(instance, _ATRIBUTO_TAMANOS, tamanos)


def _despues_de_guardar(sender, instance, raw=False, update_fields=None, **kwargs):
    if raw:
        return
    if update_fields is not None and not set(update_fields) & set(CAMPOS[sender]):
        return
    try:
        sincronizar(instance, getattr(instance, _ATRIBUTO_TAMANOS, None))
    except Exception as e:
        # Nunca romper el guardado por esto: medir_pendientes() lo corrige.
        logger.error(f"Error anotando tamaño de archivos de {sender.__name__} {instance.pk}: {e}")


def _despues_de_borrar(sender, instance, **kwargs):
    try:
        ArchivoMedido.objects.filter(modelo=NOMBRE_MODELO[sender], objeto_id=instance.pk).delete()
    except Exception as e:
        logger.error(f"Error borrando tamaños de {sender.__name__} {instance.pk}: {e}")


for _modelo in CAMPOS:
    pre_save.connect(_antes_de_guardar, sender=_modelo, dispatch_uid=f'sam_tamano_pre_{_modelo.__name__}')
    post_save.connect(_despues_de_guardar, sender=_modelo, dispatch_uid=f'sam_tamano_post_{_modelo.__name__}')
    post_delete.connect(_despues_de_borrar, sender=_modelo, dispatch_uid=f'sam_tamano_del_{_modelo.__name__}')


def uso_bytes(empresa):
    """Espacio usado por la empresa (solo los campos que cuentan para el plan)."""
    contados = Q()
    for modelo, campos in CONTADOS.items():
        contados |= Q(modelo=modelo, campo__in=campos)
    total = ArchivoMedido.objects.filter(
        Q(equipo__empresa=empresa) | Q(empresa=empresa)
    ).filter(contados).aggregate(total=Sum('tamano_bytes'))['total']
    # Documentos generales: NO se suman aquí. En la base de producción no existe la
    # columna core_documento.tamaño_archivo (aunque está en el modelo y en 0001), y
    # sumarla tumbó el tablero con un 500 el 2026-12-11. Volver a incluirlos solo
    # después de revisar la tabla real en producción.
    return total or 0


def medir_pendientes(limite_segundos=None, empresa=None):
    """
    Recorre todos los archivos y anota los que falten o hayan cambiado; borra
    las anotaciones de objetos que ya no existen. Solo llama a R2 para los que
    falten. Si hay límite de tiempo, se detiene y sigue en la próxima corrida.
    Devuelve {'medidos': n, 'borrados': n, 'completo': bool}.
    """
    inicio = time.monotonic()
    medidos = borrados = 0

    for clase, campos in CAMPOS.items():
        modelo = NOMBRE_MODELO[clase]
        anotados = {
            (a['objeto_id'], a['campo']): a['ruta']
            for a in ArchivoMedido.objects.filter(modelo=modelo).values('objeto_id', 'campo', 'ruta')
        }
        objetos = clase.objects.all()
        if clase is Empresa:
            extra = ()
        elif clase is Equipo or clase in DE_EMPRESA:
            extra = ('empresa',)
        else:
            extra = ('equipo',)
        if empresa is not None:
            if clase is Empresa:
                objetos = objetos.filter(pk=empresa.pk)
            elif clase is Equipo or clase in DE_EMPRESA:
                objetos = objetos.filter(empresa=empresa)
            else:
                objetos = objetos.filter(equipo__empresa=empresa)
        vistos = set()
        for obj in objetos.only('pk', *campos, *extra).iterator():
            vistos.add(obj.pk)
            for campo in campos:
                archivo = getattr(obj, campo, None)
                ruta = archivo.name if archivo else ''
                if (anotados.get((obj.pk, campo)) or '') != ruta:
                    if limite_segundos and time.monotonic() - inicio > limite_segundos:
                        return {'medidos': medidos, 'borrados': borrados, 'completo': False}
                    sincronizar(obj)
                    medidos += 1
                    break
        if empresa is None:
            huerfanos = {oid for oid, _ in anotados} - vistos
            if huerfanos:
                borrados += ArchivoMedido.objects.filter(modelo=modelo, objeto_id__in=huerfanos).delete()[0]

    return {'medidos': medidos, 'borrados': borrados, 'completo': True}
