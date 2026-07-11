# nix-config

Flake-based NixOS configuration for the host **`nixos`** — a
desktop/server workstation running XFCE plus a stack of self-hosted
services. Pulls in `home-manager`, `agenix`, `nixos-hardware` and
`authentik-nix`.

Lives at `/etc/nixos` and is a git repo. The flake reads files from the
git tree, so **new or moved files must be `git add`-ed before
`nixos-rebuild` / `nix eval` can see them**.

## Rebuild

```sh
update                                      # alias: sudo nixos-rebuild switch --flake .#nixos
sudo nixos-rebuild build --flake .#nixos    # eval + build, no activation
sudo nixos-rebuild test  --flake .#nixos    # apply without making it the boot default
nix fmt                                     # format with alejandra
nix flake update                            # bump all inputs in flake.lock
```

## Layout

```
flake.nix                # inputs + nixosConfigurations.nixos
nixos/
  configuration.nix      # base: overlays, nix settings, agenix, openssh
  config/                # shared fragments (common, graphical, network, llm, nvidia, home-manager)
  desktop/               # the host config + per-service modules (media, monitoring, authentik, ...)
home-manager/            # user (raj) home-manager config
modules/                 # reusable NixOS / HM modules exported by the flake
overlays/ pkgs/          # custom packages + unstable overlay (pkgs.unstable)
secrets/                 # agenix-encrypted .age secrets
```

Adding a system service = create `nixos/desktop/<service>.nix` and add it
to the `imports` list in `nixos/desktop/configuration.nix`.

## More

See [`CLAUDE.md`](./CLAUDE.md) for the full guide: conventions, storage
layout (mergerfs `/media` pool, `/srv/data` service dirs), networking,
secrets workflow, hardware notes and common pitfalls.
