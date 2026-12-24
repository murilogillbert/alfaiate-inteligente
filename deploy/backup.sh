#!/bin/sh
# Copia o banco e as fotos de produtos. Fotos e medidas de clientes ficam de fora (LGPD).
set -eu
umask 077
run() {
    stamp=$(date +%Y%m%d-%H%M%S)
    pg_dump -h db -U virfi -d virfi -Fc --exclude-table-data=jobs -f "/backups/banco-$stamp.dump.tmp"
    mv "/backups/banco-$stamp.dump.tmp" "/backups/banco-$stamp.dump"
    if [ -d /data/products ]; then
        tar -czf "/backups/produtos-$stamp.tar.gz" -C /data products
    fi
    find /backups -type f -mtime +"${BACKUP_DAYS:-14}" -delete
    echo "backup $stamp pronto"
}
if [ "${1:-}" = "agora" ]; then run; exit 0; fi
while true; do
    run || echo "BACKUP FALHOU" >&2
    sleep 86400
done
