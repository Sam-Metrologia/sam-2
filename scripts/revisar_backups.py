"""
Verifica los backups diarios de la base de datos en R2/S3 (los que sube scripts/backup_to_s3.py).

Lo corre .github/workflows/verificar-backup.yml. Si algo falla, el workflow queda en rojo y
GitHub le manda su propio aviso por correo al dueño del repositorio (no depende de secretos de
correo, que nunca funcionaron en daily-backup.yml).

Uso:
  python scripts/revisar_backups.py edad --max-horas 36
      Falla si el backup más reciente tiene más de N horas o pesa menos de --min-mb.
  python scripts/revisar_backups.py descargar --destino backup.sql.gz
      Descarga el backup más reciente (para la prueba de restauración).

Variables de entorno: las mismas de backup_to_s3.py (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,
AWS_BACKUP_BUCKET, AWS_S3_ENDPOINT_URL, AWS_S3_REGION_NAME).
"""
import argparse
import os
import sys
from datetime import datetime, timezone

import boto3

PREFIJO = 'backups/database/'


def cliente():
    endpoint = os.environ.get('AWS_S3_ENDPOINT_URL', '').strip()
    kwargs = {
        'aws_access_key_id': os.environ.get('AWS_ACCESS_KEY_ID'),
        'aws_secret_access_key': os.environ.get('AWS_SECRET_ACCESS_KEY'),
    }
    if endpoint:
        kwargs['endpoint_url'] = endpoint
        kwargs['region_name'] = 'auto' if 'r2.cloudflarestorage.com' in endpoint else os.environ.get('AWS_S3_REGION_NAME', 'us-east-2')
    else:
        kwargs['region_name'] = os.environ.get('AWS_S3_REGION_NAME', 'us-east-2')
    return boto3.client('s3', **kwargs)


def ultimo_backup(s3, bucket):
    ultimo = None
    for pagina in s3.get_paginator('list_objects_v2').paginate(Bucket=bucket, Prefix=PREFIJO):
        for obj in pagina.get('Contents', []):
            if obj['Key'].endswith('.sql.gz') and (ultimo is None or obj['LastModified'] > ultimo['LastModified']):
                ultimo = obj
    return ultimo


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='accion', required=True)
    p_edad = sub.add_parser('edad')
    p_edad.add_argument('--max-horas', type=float, default=36)
    p_edad.add_argument('--min-mb', type=float, default=10)
    p_desc = sub.add_parser('descargar')
    p_desc.add_argument('--destino', default='backup.sql.gz')
    args = parser.parse_args()

    bucket = os.environ.get('AWS_BACKUP_BUCKET', 'sam-metrologia-backups1')
    s3 = cliente()
    ultimo = ultimo_backup(s3, bucket)
    if ultimo is None:
        print(f'ERROR: no hay ningún backup en {bucket}/{PREFIJO}')
        sys.exit(1)

    horas = (datetime.now(timezone.utc) - ultimo['LastModified']).total_seconds() / 3600
    mb = ultimo['Size'] / (1024 * 1024)
    print(f"Último backup: {ultimo['Key']} ({mb:.1f} MB, hace {horas:.1f} h)")

    if args.accion == 'edad':
        errores = []
        if horas > args.max_horas:
            errores.append(f'tiene {horas:.1f} h (máximo {args.max_horas:.0f} h): el backup diario no está corriendo')
        if mb < args.min_mb:
            errores.append(f'pesa {mb:.1f} MB (mínimo {args.min_mb:.0f} MB): puede estar vacío o cortado')
        for e in errores:
            print(f'ERROR: el último backup {e}')
        sys.exit(1 if errores else 0)

    s3.download_file(bucket, ultimo['Key'], args.destino)
    print(f'Descargado en {args.destino}')


if __name__ == '__main__':
    main()
