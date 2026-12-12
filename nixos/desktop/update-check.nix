{ pkgs, ... }:
let
  maintenance = pkgs.writeShellApplication {
    name = "nixos-maintenance";
    runtimeInputs = with pkgs; [ python3 nix git gnutar gzip systemd coreutils util-linux diffutils ];
    text = ''
      if [[ "''${1:-}" == deploy ]]; then
        exec systemd-inhibit --what=sleep --why=NixOS-deployment python3 ${./scripts/nixos-maintenance.py} "$@"
      fi
      exec python3 ${./scripts/nixos-maintenance.py} "$@"
    '';
  };
in {
  environment.systemPackages = [ maintenance ];
  # Initial installation can link just these units without switching unrelated
  # working-tree changes. Retire those higher-priority links on the next rebuild.
  system.activationScripts.nixos-update-check-bootstrap.text = ''
    for unit in nixos-update-check.service nixos-update-check.timer; do
      link="/etc/systemd/system.control/$unit"
      case "$(readlink "$link" 2>/dev/null || true)" in
        /var/lib/nixos-update-check/bootstrap/*) rm "$link" ;;
      esac
    done
    link=/etc/systemd/system.control/timers.target.wants/nixos-update-check.timer
    if [ "$(readlink "$link" 2>/dev/null || true)" = ../nixos-update-check.timer ]; then
      rm "$link"
    fi
    if [ -L /var/lib/nixos-update-check/maintenance ]; then
      ln -sfn ${maintenance}/bin/nixos-maintenance /var/lib/nixos-update-check/maintenance
    fi
  '';
  systemd.services.nixos-update-check = {
    description = "Build weekly NixOS update candidate without activating it";
    wants = [ "network-online.target" ];
    after = [ "network-online.target" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${pkgs.systemd}/bin/systemd-inhibit --what=sleep --why=NixOS-update-build ${maintenance}/bin/nixos-maintenance check";
      StateDirectory = "nixos-update-check";
      StateDirectoryMode = "0700";
      UMask = "0077";
      Nice = 10;
      IOSchedulingClass = "idle";
      TimeoutStartSec = "12h";
    };
  };
  systemd.timers.nixos-update-check = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "Sun *-*-* 10:00:00 Australia/Melbourne";
      Persistent = true;
      Unit = "nixos-update-check.service";
    };
  };
}
