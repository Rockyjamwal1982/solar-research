#!/bin/sh
# One compressed dump a day, checked after writing, old ones removed. "sh backup.sh once" makes a single dump.
one() {
  f=/backups/vso_$(date -u +%Y%m%d_%H%M).dump
  if pg_dump -h db -U vso -Fc vso -f "$f.part" 2>/tmp/err && pg_restore -l "$f.part" >/dev/null; then mv "$f.part" "$f"; echo "backup ok $f"; find /backups -name 'vso_*.dump' -mtime +"${KEEP_DAYS:-14}" -delete
  else echo "BACKUP FAILED"; cat /tmp/err; rm -f "$f.part"; return 1; fi
}
[ "$1" = once ] && { one; exit $?; }
while true; do one; sleep 86400; done
