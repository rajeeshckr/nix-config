{ pkgs, ... }:

{
  # Allow wheel group to sudo without password
  security.sudo.wheelNeedsPassword = false;

  users.groups.raj = {};
  users.users.raj = {
    isNormalUser = true;
    description = "raj";
    group = "raj";
    shell = pkgs.zsh;
    # wheel → sudo, docker/wireshark → those groups, networkmanager → manage wifi
    extraGroups = [ "wheel" "docker" "wireshark" "networkmanager" ];
    openssh.authorizedKeys.keys = [
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMX7Ty1TvVNqSlBFRuyt3dAfCIaRxRke1eG28/YAA4GL rajeesh.ckr@gmail.com"
      "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAACAQDZNeEOWfDR8Rk6gLlOh0bT4BBIu0HmjXpBQWRb76rHfTZc5AKrHF5u1xqSbWltNcNtJ5yUg/JCKTx4RQMHfA5lX5S9jRsGQKIWmghz0DM6ElO2yXiQ9DkPdD4YHIUq/Y2VjH9lzYTLrZhZEosxxzQPfIAF0pXCZqTd/4O+nGoX0dV5KjXXXYa5HWJ0mLginy0yahFO9dfJBg0K27vDLeij8WNVuENZGChy3j5303qiuEHe23OxnsiIsZZ2TA6kfpOcL20s4HzDcAfMzlf6gX3Nk8I5db5jJwE4hKwbzHvxhfvoJSSBtdmRgTmW0htvMSmEckP5t7pWsIuQDWfk/d7xvBLvXhc0kxWDQ+QsKzDPSbqLszTTFFpGwtMApoV7sPjZOW7iLw1HH/Fd7uZ94EbHXq/qmBaxRugz0ChbucwnfdXAQcG9CsZFHZ0kBvz1BKdAQqLb4coS0J2mzpUcUcFedzlZKbD0pxEVOF4EeUm2mcGTKBE4I5ZcmCiS9TNlNMB0XjhWLZw/9tORfULtkKQ/2h5b82tPCmNfhn+pmtncooJSWgVb5E+e96ii2QyJApWSK+7Wci34gNnuPChR3tQ6VMiKhX7SpK+NsT9OKIisgha3CVAenwISrcVoerSgAzExTmh9ysRHl1FlPUYYBrJ3a/EMkNYCIoN3EGv1Rrg8PQ== rajeesh.ckr@gmail.com"
    ];
  };
}
