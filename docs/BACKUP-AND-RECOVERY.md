# Backup and recovery

The `backup` service writes one compressed database dump a day to `backups/`, checks that it can be read, and deletes dumps older than `BACKUP_KEEP_DAYS` (14).

**Keep a copy elsewhere.** A backup on the same server is lost with the server. From another machine, daily:

    rsync -a root@SERVER:/opt/vso/backups/ ~/vso-backups/

Also keep `.env` somewhere safe and private.

| Task | Command |
|---|---|
| Back up now | `docker compose exec backup sh /backup.sh once` |
| Restore | `./deploy/restore.sh backups/vso_YYYYMMDD_HHMM.dump` |
| Rebuild one dataset | `docker compose exec worker python -m app.cli import flares daily timeline` |

Restore stops the platform, replaces the database, prints the number of days recovered and starts again. This was tested by deleting observations and accounts and restoring them.

**New server.** Follow DEPLOYMENT steps 2 to 4 with the same `.env`, copy the latest dump into `backups/`, then restore.

**What cannot be downloaded again:** accounts, hypotheses, saved analyses, added verses, reports and the audit log. They exist only in the database, so the backup is their only copy. Observations can always be fetched again. The original files are kept under their SHA-256 checksums in the `data` volume.
