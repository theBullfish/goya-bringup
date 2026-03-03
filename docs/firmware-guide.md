# Firmware Acquisition Guide

## Overview

Goya firmware is distributed by Habana Labs (now Intel) via their Artifactory repository
at `vault.habana.ai`. The Goya-era packages use an **older naming convention** that differs
from newer Gaudi packages, which makes them harder to find.

## Required Firmware Files

| File | Size | Purpose |
|------|------|---------|
| `goya-boot-fit.itb` | ~771 KB | U-Boot FIT image — goes into SPI flash or SRAM |
| `goya-fit.itb` | ~9.7 MB | Linux FIT image — loaded into DDR by driver |

Both files are contained in the `habanalabs-firmware` Debian package.

## Download Steps

### 1. Find the Package

The firmware package for Goya v1.1.1-94 is at:

```
https://vault.habana.ai/artifactory/debian/bionic/pool/main/h/habanafirmware/
```

Note the directory name is `habanafirmware/` (old convention), not `habanalabs-firmware/`
(new convention used for Gaudi+).

The specific package:
```
habanalabs-firmware-1.1.1-94.amd64.deb
```

### 2. Download

```bash
wget "https://vault.habana.ai/artifactory/debian/bionic/pool/main/h/habanafirmware/habanalabs-firmware-1.1.1-94.amd64.deb"
```

If the URL has changed, browse the Artifactory API:
```bash
# List available versions
curl -s "https://vault.habana.ai/artifactory/api/storage/debian/bionic/pool/main/h/habanafirmware/" | python3 -m json.tool

# Or search for Goya packages
curl -s "https://vault.habana.ai/artifactory/api/search/artifact?name=habanalabs-firmware-1.1" | python3 -m json.tool
```

### 3. Extract

```bash
mkdir -p /tmp/goya_fw
dpkg-deb -x habanalabs-firmware-1.1.1-94.amd64.deb /tmp/goya_fw/

# Firmware files are at:
ls -la /tmp/goya_fw/lib/firmware/habanalabs/goya/
# goya-boot-fit.itb  (~771 KB)
# goya-fit.itb       (~9.7 MB)
```

### 4. Install (for driver use)

The habanalabs driver expects firmware at `/lib/firmware/habanalabs/goya/`:

```bash
sudo mkdir -p /lib/firmware/habanalabs/goya/
sudo cp /tmp/goya_fw/lib/firmware/habanalabs/goya/goya-boot-fit.itb /lib/firmware/habanalabs/goya/
sudo cp /tmp/goya_fw/lib/firmware/habanalabs/goya/goya-fit.itb /lib/firmware/habanalabs/goya/
```

**For engineering samples**: These files at `/lib/firmware/` are only used by the driver
*after* the card reaches `WAITING_FOR_BOOT_FIT` (status 16). You still need to program
the SPI flash first with `goya_spi_flash.py`.

## Other Useful Packages

### habanatools (TPC Compiler + Simulator)

Contains `tpc-clang`, `tpc-llvm-objdump`, and the TPC simulator:

```
https://vault.habana.ai/artifactory/debian/bionic/pool/main/h/habanatools/habanatools_1.1.1-94_amd64.deb
```

### habanalabs-firmware-tools (hl-smi)

Contains `hl-smi` (Habana System Management Interface) and `libhlml.so`:

```
https://vault.habana.ai/artifactory/debian/bionic/pool/main/h/habanalabs-firmware-tools/habanalabs-firmware-tools_1.1.1-94_amd64.deb
```

### habanalabs-dkms (Kernel Driver Source)

The out-of-tree DKMS driver source for older kernels:

```
https://vault.habana.ai/artifactory/debian/bionic/pool/main/h/habanalabs-dkms/habanalabs-dkms-1.1.1-94.all.deb
```

**Note**: Modern kernels (5.1+) include the `habanalabs` driver in-tree under
`drivers/accel/habanalabs/`. The DKMS package is mainly useful for its header files
and register definitions.

## Version Compatibility

Goya support was dropped after SynapseAI v1.1.x. Packages for v1.2+ and newer are
for Gaudi/Gaudi2 only. Always use v1.1.x packages for Goya.

| Version | Goya Support | Notes |
|---------|-------------|-------|
| 1.1.1-94 | Yes | Last known Goya release |
| 1.2.x+ | No | Gaudi only |
| 1.6.x+ | No | Gaudi2 added |

## Vault Navigation Tips

The Habana Artifactory vault organizes packages differently than you might expect:

- **bionic/** — Ubuntu 18.04 packages (Goya era)
- **focal/** — Ubuntu 20.04 packages (Gaudi era)
- **jammy/** — Ubuntu 22.04 packages (Gaudi2 era)

For Goya, always look under `bionic/`.

The directory structure under `pool/main/h/` uses the source package name as the
directory. Goya-era firmware uses `habanafirmware/` while newer uses `habanalabs-firmware/`.

To list all available packages under a directory:
```bash
curl -s "https://vault.habana.ai/artifactory/api/storage/debian/bionic/pool/main/h/" | \
    python3 -c "import json,sys; [print(c['uri']) for c in json.load(sys.stdin).get('children',[])]"
```
