{ pkgs, ... }:

{
  imports =
    [
      ./users.nix
    ];

  # enable zsh integration with nix
  programs.zsh = {
    enable = true;
    autosuggestions.enable = true;
    syntaxHighlighting.enable = true;

      ohMyZsh = {
        enable = true;
        # `thefuck` plugin dropped: the tool was removed from nixpkgs 25.11
        # (replaced system-wide by `pay-respects`), so the plugin only errored
        # on shell startup.
        plugins = [ "git" ];
        theme = "jonathan";
      };
      
    shellAliases = {
      ll = "ls -l";
      update = "sudo nixos-rebuild switch --flake .#nixos";
    };
  };

  services.smartd = {
    enable = true;
  };
}
