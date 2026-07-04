# Chords — guitar chord / lyrics sync backend.
#
# Runs the Fastify/SQLite API server as an OCI container (GHCR image).
# Data persists on the SSD at /srv/data/chords. The API is reachable on
# localhost:4000 — route it through the existing Cloudflare Tunnel by
# adding a public hostname in the dashboard (chords.rajeeshckr.uk →
# HTTP → localhost:4000) rather than running a second cloudflared.
#
# The JWT_SECRET is stored in an agenix env file:
#   cd /etc/nixos/secrets
#   agenix -e chords-jwt.age
#   # paste exactly one line:
#   #   JWT_SECRET=<openssl rand -hex 32>
#
# Post-deploy:
#   curl http://localhost:4000/health
#   systemctl status podman-chords-backend
#   journalctl -u podman-chords-backend -f
{ config, lib, pkgs, ... }:

let
  dataDir = "/srv/data/chords";
in
{
  age.secrets.chords-jwt = {
    file = ../../secrets/chords-jwt.age;
    mode = "0400";
  };

  systemd.tmpfiles.rules = [
    "d /srv/data 0755 root root - -"
    "d ${dataDir} 0750 root root - -"
  ];

  virtualisation.oci-containers.containers.chords-backend = {
    image = "ghcr.io/rajeeshckr/chords-backend:latest";
    autoStart = true;
    environment = {
      PORT = "4000";
      HOST = "0.0.0.0";
      DB_FILE = "/data/chords.db";
      ALLOW_REGISTRATION = "true";
    };
    environmentFiles = [ config.age.secrets.chords-jwt.path ];
    volumes = [ "${dataDir}:/data" ];
    ports = [ "127.0.0.1:4000:4000" ];
  };
}
