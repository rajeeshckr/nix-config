# Scheduled package updates

`nixos-update-check.timer` runs Sundays at 10:00 Australia/Melbourne. A missed
run is caught up after boot. It updates **all** flake inputs, including
`nixpkgs-unstable`, in a root-only snapshot and builds a candidate system.
It does not activate that system, reboot, or modify `/etc/nixos/flake.lock`.
Builds use one job with two cores to limit memory use during CUDA compilation.
The snapshot includes tracked working-tree changes; inspect `source_changes`
in the report before approving a candidate. New files must be staged first.

```sh
sudo systemctl start --no-block nixos-update-check.service
sudo /var/lib/nixos-update-check/maintenance status
sudo journalctl -u nixos-update-check.service -e
```

After a full rebuild, `sudo nixos-maintenance status` also works. The initial
installation links only the maintenance units, so unrelated pending system
changes are not activated. The module retires those bootstrap unit links on
the next rebuild.

Review `/var/lib/nixos-update-check/latest.json`, the candidate's `lock.diff`,
and build logs. Failed builds remain failed systemd units, visible to the
existing node-exporter systemd collector. No email or chat alerts are sent.
Up to four candidates without deployment backups are retained; backups are
not automatically deleted. Keep an eye on disk use.

## Explicit deployment

Run this only for the exact candidate you have reviewed:

```sh
sudo /var/lib/nixos-update-check/maintenance deploy /var/lib/nixos-update-check/candidates/TIMESTAMP
```

Deployment refuses a changed checkout or running system. It checks disk space,
dumps all PostgreSQL databases with the currently installed `pg_dumpall`, and
briefly stops the media services, Vaultwarden, Home Assistant, Chords and Spliit
that were running. It archives `/srv/data`, `/var/lib/transmission`, and
`/var/lib/hass`, then restarts those services even if archiving fails. It also
backs up `/etc/nixos`. These are **local pre-upgrade recovery copies**, not
off-machine backups or a complete host backup; media files and other `/var/lib`
service state (such as OpenClaw) are not included. PostgreSQL dumps are
transaction-consistent per database, not a single cross-application snapshot.

The candidate is activated with `test`. Previously running monitored services
must return, Jellyfin and Spliit HTTP health checks must pass, and no new failed
units may appear. Only then is it made the boot default and its lock file copied
back if the checkout has remained unchanged. No automatic reboot occurs;
kernel updates still require a later reboot. A failed activation can leave
parts of the candidate running. Read its report and journal before recovery.

The backup records the previous system path. There is deliberately no automatic
database downgrade: restoring old binaries after a schema migration may require
restoring the corresponding data backup with the service stopped. A NixOS
generation rollback alone does not roll back application databases.

## Security maintenance

For an urgent security fix, start the check immediately instead of waiting for
Sunday, review the candidate and deploy it using the same backup/check workflow.
This timer does not monitor upstream advisories, upgrade pinned container images,
or change release branches. NixOS and Home Manager follow the `26.11` release;
future release upgrades still require an explicit branch migration.
