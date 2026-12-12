{ config, lib, ... }:
{
  nixpkgs.config = {
    nvidia.acceptLicense = true;
  };

  boot.blacklistedKernelModules = [ "nouveau" "nvidiafb" ];

  # Helpful on very new GPUs while waiting for official support
  boot.kernelParams = [
    "nvidia.NVreg_OpenRmEnableUnsupportedGpus=1"
  ];

  # Enable OpenGL/graphics stack
  hardware.graphics = {
    enable = true;
    enable32Bit = true; # required for Steam and other 32-bit apps
  };

  # Keep "nvidia" here even though the desktop is driven by the AMD iGPU: the
  # NixOS `hardware.nvidia` stack (kernel module + CUDA/UVM) is only built when
  # "nvidia" is in `videoDrivers`. PRIME offload (below) makes the AMD iGPU the
  # primary display GPU, so X/Wayland never render on the NVIDIA card — it stays
  # fully dedicated to compute (ollama/vLLM) and is only used on demand via the
  # `nvidia-offload` wrapper.
  services.xserver.videoDrivers = [ "nvidia" ];

  hardware = {

    nvidia = {
      modesetting.enable = true;
      powerManagement = {
        # Enabled so CUDA/UVM survives the nightly suspend/resume cycle
        # (nixos/desktop/nightly-suspend.nix). Without it, resume leaves the
        # NVIDIA UVM state corrupted: nvidia-smi/NVML keeps working, but every
        # CUDA init fails with "unknown error", so ollama silently falls back
        # to CPU and the OpenClaw agent (qwen2.5:7b) becomes painfully slow.
        # This installs nvidia-suspend/resume services + sets
        # NVreg_PreserveVideoMemoryAllocations=1 to save/restore VRAM properly.
        enable = true;
        finegrained = false;
      };
      open = true;
      nvidiaSettings = true;
      nvidiaPersistenced = true;
      # Use the stable driver's maintained kernel patches and security updates.
      package = config.boot.kernelPackages.nvidiaPackages.stable;

      # Drive the display off the AMD Raphael iGPU and keep the RTX 5070 Ti
      # purely for compute. Bus IDs are decimal (lspci reports hex):
      #   NVIDIA   01:00.0        -> PCI:1:0:0
      #   AMD iGPU 10:00.0 (0x10) -> PCI:16:0:0
      # `nvidia-offload <cmd>` runs a program on the NVIDIA GPU on demand.
      prime = {
        offload = {
          enable = true;
          enableOffloadCmd = true;
        };
        nvidiaBusId = "PCI:1:0:0";
        amdgpuBusId = "PCI:16:0:0";
      };
    };
  };

}
