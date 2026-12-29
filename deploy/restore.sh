#!/usr/bin/env bash
# Usage: ./deploy/restore.sh backups/vso_YYYYMMDD_HHMM.dump     Replaces the current database with the backup.
set -euo pipefail
F=${1:?give the backup file}; [ -s "$F" ] || { echo "File not found: $F"; exit 1; }
read -rp "This replaces the whole research database. Type RESTORE to go on: " A; [ "$A" = RESTORE ] || exit 1
C="docker compose"; $C stop api worker web backup; $C up -d --wait db
$C exec -T db psql -v ON_ERROR_STOP=1 -U vso -d postgres -c "drop database if exists vso with (force)" -c "create database vso owner vso"
$C exec -T db psql -v ON_ERROR_STOP=1 -U vso -d vso -c "create extension if not exists timescaledb" -c "select timescaledb_pre_restore()"
$C exec -T db pg_restore -U vso -d vso --no-owner < "$F" || echo "pg_restore reported warnings; the check below decides."
$C exec -T db psql -v ON_ERROR_STOP=1 -U vso -d vso -c "select timescaledb_post_restore()" -c "analyze"
$C exec -T db psql -U vso -d vso -c "select count(*) as days, max(date) as latest from solar_observations"
$C up -d
