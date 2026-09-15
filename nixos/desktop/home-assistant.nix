{ config, lib, pkgs, ... }:

# Home Assistant — declarative, native NixOS install.
# https://wiki.nixos.org/wiki/Home_Assistant
#
# Architecture (same tunnel-fronted pattern as vaultwarden.nix):
#   browser / mobile app
#         │  HTTPS
#         ▼
#   Cloudflare edge → cloudflared (QUIC tunnel)
#         │  HTTP, loopback only
#         ▼
#   nginx :80  (ha.rajeeshckr.uk vhost, see nixos/config/network/internet-access.nix)
#         │  HTTP, 127.0.0.1
#         ▼
#   home-assistant :8123  (binds loopback only)
#         │
#         └─ recorder/history → PostgreSQL (db `hass`, local peer auth)
#
# TLS terminates at Cloudflare's edge; nginx and HA both speak plain HTTP on
# the loopback hop. HA is bound to 127.0.0.1 and 8123 is deliberately NOT in
# the firewall — the only reachable path is the nginx vhost.
#
# One-time provisioning (mirror in the Cloudflare dashboard):
#   Zero Trust → Networks → Tunnels → nixos-home → Public Hostname:
#       ha.rajeeshckr.uk → HTTP → localhost:80
#   (nginx routes by Host header to 127.0.0.1:8123.)
#
# First start:
#   After `update`, browse to https://ha.rajeeshckr.uk and complete the
#   onboarding flow (it creates your first user). The extraComponents below
#   are exactly the deps that onboarding needs. You may see transient
#   `ModuleNotFoundError` lines in the journal for integrations HA
#   auto-discovered on the LAN — add the matching component name to
#   extraComponents to silence them (see the wiki "First start" section).

{
  services.home-assistant = {
    enable = true;

    extraComponents = [
      # Components required to complete the onboarding flow.
      "analytics"
      "google_translate"
      "met"
      "radio_browser"
      "shopping_list"
      # Recommended for fast zlib compression.
      # https://www.home-assistant.io/integrations/isal
      "isal"

      # Integrations we actively use. On NixOS the HA package only bundles the
      # components listed here (plus those inferred from `config`), so a config
      # flow for an undeclared integration fails with "Invalid handler
      # specified". Add the integration's domain here, then rebuild.
      "nest" # Google Nest (SDM API) — needs Device Access + OAuth, see below
    ];

    # Extra Python deps that aren't pulled in automatically:
    #   - psycopg2: recorder ↔ PostgreSQL driver.
    #   - grpcio: the `nest` integration's `google-nest-sdm` lib imports
    #     `grpc`, but nixpkgs doesn't propagate grpcio into HA's env for that
    #     component, so its config flow fails to import ("No module named
    #     'grpc'" → "Invalid handler specified"). Inject it explicitly.
    extraPackages = ps: with ps; [ psycopg2 grpcio ];

    config = {
      # Pulls in the standard baseline set of integrations (frontend, history,
      # mobile_app, etc.). https://www.home-assistant.io/integrations/default_config/
      default_config = { };

      # Recorder/history in PostgreSQL rather than the default SQLite.
      # `postgresql://@/hass` = connect over the local unix socket as the
      # running user (`hass`) via peer auth — no password, no TCP.
      recorder.db_url = "postgresql://@/hass";

      http = {
        # Loopback only — nginx terminates the tunnel hop and proxies in.
        server_host = "127.0.0.1";
        # Trust the X-Forwarded-* headers nginx sets so HA logs / rate-limits
        # against the real client rather than the loopback proxy.
        use_x_forwarded_for = true;
        trusted_proxies = [ "127.0.0.1" "::1" ];
      };
    };
  };

  # Provision the recorder database. `services.postgresql` is already enabled
  # elsewhere (authentik-nix); enable + ensure* lists are additive, so this
  # just adds the `hass` role/db alongside authentik's without conflict.
  services.postgresql = {
    enable = true;
    ensureDatabases = [ "hass" ];
    ensureUsers = [
      {
        name = "hass";
        ensureDBOwnership = true;
      }
    ];
  };

  # Firewall: deliberately not opening 8123 — reachable only via the nginx
  # vhost on 80 (Cloudflare Tunnel). Add it to allowedTCPPorts in
  # internet-access.nix if you ever want raw LAN access for debugging.
}
