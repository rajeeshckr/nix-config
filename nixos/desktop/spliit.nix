{ config, ... }:

# Spliit — self-hosted, account-free expense sharing.
#
# Architecture:
#
#   browser → Cloudflare Tunnel → nginx → Spliit :3100 (loopback only)
#                                           │
#                                           └─ PostgreSQL Unix socket
#
# Spliit uses PostgreSQL and Prisma. Rather than give a container a database
# password or expose PostgreSQL over TCP, the app runs as the `spliit` system
# user and connects through the local Unix socket using PostgreSQL peer auth.
# The database role and the system user deliberately have the same name/UID.
#
# First deployment:
#   1. Run `sudo nixos-rebuild switch --flake /etc/nixos#nixos`.
#   2. Add `spliit.rajeeshckr.uk → HTTP → localhost:80` as a Public Hostname
#      on the existing Cloudflare Tunnel (the tunnel is remote-managed).
#   3. Open https://spliit.rajeeshckr.uk and create a group.
#
# Health check:
#   curl http://127.0.0.1:3100/api/health/readiness
#
# Backups:
#   A compressed PostgreSQL dump runs daily at 03:45 and retains the most
#   recent successful backup plus the preceding one in
#   /srv/data/spliit/postgresql-backups. This is a local recovery copy, not an
#   off-machine disaster-recovery backup.
#
# Spliit is intentionally account-free: group URLs act as bearer links. Share
# them only with participants you trust. Receipt uploads and AI receipt/category
# extraction remain off until S3/OpenAI-compatible credentials are deliberately
# configured.

let
  dataDir = "/var/lib/spliit";
  port = 3100;
  databaseUrl = "postgresql://spliit@localhost/spliit?host=/run/postgresql&sslmode=disable";
in
{
  # 996 is currently unused on this host. Keeping the ID static makes the
  # container process and the host-side PostgreSQL peer identity match.
  users.groups.spliit.gid = 996;
  users.users.spliit = {
    isSystemUser = true;
    uid = 996;
    group = "spliit";
    description = "Spliit expense-sharing service";
  };

  # The database is supplied by the PostgreSQL instance already used by
  # Authentik and Home Assistant. `ensure*` declarations are additive.
  services.postgresql = {
    enable = true;
    ensureDatabases = [ "spliit" ];
    ensureUsers = [
      {
        name = "spliit";
        ensureDBOwnership = true;
      }
    ];
  };

  # Persist Next.js's runtime cache without giving the container access to any
  # other host data. Expense data itself lives in PostgreSQL.
  systemd.tmpfiles.rules = [
    "d ${dataDir}       0750 spliit spliit - -"
    "d ${dataDir}/cache 0750 spliit spliit - -"
    "d /srv/data        0755 root    root    - -"
    "d /srv/data/spliit 0700 postgres postgres - -"
  ];

  # NixOS's built-in PostgreSQL backup service writes atomically, compresses
  # dumps with zstd, and rotates the prior successful dump to `.prev`. Keeping
  # this Spliit-only avoids unexpectedly changing the backup policy for
  # Authentik and Home Assistant, which share the same PostgreSQL instance.
  services.postgresqlBackup = {
    enable = true;
    databases = [ "spliit" ];
    location = "/srv/data/spliit/postgresql-backups";
    startAt = "*-*-* 03:45:00";
    compression = "zstd";
    compressionLevel = 6;
  };

  virtualisation.oci-containers.containers.spliit = {
    # Current upstream linux/amd64 release, pinned by digest for repeatable
    # deployments. Update the tag and digest together when upgrading.
    image = "ghcr.io/spliit-app/spliit:1.19.0@sha256:07021048e803b0ef11dca24b4ffb59be8ad84324fa7b84c18d182461f1df532f";
    serviceName = "spliit";
    autoStart = true;
    pull = "missing";

    # The process UID is the host `spliit` user, enabling PostgreSQL peer auth
    # through the read-only Unix-socket mount below.
    user = "996:996";

    environment = {
      BASE_URL = "https://spliit.rajeeshckr.uk";
      DEFAULT_CURRENCY_CODE = "AUD";
      # The container listens on its own network interface; the port mapping
      # below is what restricts access on the host to loopback only.
      HOSTNAME = "0.0.0.0";
      PORT = toString port;
      POSTGRES_PRISMA_URL = databaseUrl;
      POSTGRES_URL_NON_POOLING = databaseUrl;
    };

    volumes = [
      "${dataDir}/cache:/usr/app/.next/cache"
      "/run/postgresql:/run/postgresql:ro"
    ];

    # Never expose Spliit's HTTP listener directly to the LAN/WAN. nginx is
    # the only host-side client, via this loopback-only published port.
    ports = [ "127.0.0.1:${toString port}:${toString port}" ];
  };

  # `postgresql.target` only becomes active after the database and its
  # declarative roles are ready, so Spliit's migration-on-start cannot race
  # the database/role provisioning step.
  systemd.services.spliit = {
    requires = [ "postgresql.target" ];
    after = [ "postgresql.target" ];
  };
}
