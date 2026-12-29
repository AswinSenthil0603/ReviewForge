# PostgreSQL backups and recovery

Run these commands from the ReviewForge project directory in PowerShell with the Compose database running. Keep each dump in a private, encrypted folder outside the repository. Dumps include private review content and account data. Save your environment settings and GitHub credentials separately in a secure store.

## Create a backup

Back up before migrations and regularly during use. The custom archive excludes active login sessions. Copying the binary archive from the container avoids shell encoding changes.

```powershell
$stamp = Get-Date -Format yyyyMMddHHmmss
$archive = "reviewforge-$stamp.dump"
docker compose exec -T db pg_dump -U reviewforge -d reviewforge -Fc --exclude-table-data=public.sessions -f "/tmp/$archive"
docker compose exec -T db pg_restore --list "/tmp/$archive"
docker compose cp "db:/tmp/$archive" "../$archive"
```

Check every command succeeds. Move the archive to encrypted backup storage and remove the temporary container copy once verified.

## Rehearse restoration

Use a trusted archive. Set the filename to an existing backup and choose a fresh database name. Stop if database creation fails. The rehearsal keeps API and worker connections on the original database.

```powershell
$archive = 'reviewforge-YYYYMMDDHHMMSS.dump'
$target = 'reviewforge_restore_' + (Get-Date -Format yyyyMMddHHmmss)
docker compose cp "../$archive" "db:/tmp/$archive"
docker compose exec -T db createdb -U reviewforge $target
docker compose exec -T db pg_restore -U reviewforge --no-owner --single-transaction -d $target "/tmp/$archive"
docker compose exec -T db psql -U reviewforge -d $target -c 'SELECT name FROM schema_migrations ORDER BY name'
docker compose exec -T db psql -U reviewforge -d $target -c 'SELECT state, count(*) FROM reviews GROUP BY state'
```

Compare migration versions and counts with the snapshot. For actual recovery, stop the API and worker, recheck repository access and provider consent against current permissions, and reconcile pending jobs with GitHub to avoid duplicate posts. Update the database name in the shared Compose DATABASE_URL to the verified target and start the API before the worker. Keep the previous database available for rollback.
