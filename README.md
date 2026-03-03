# goya-bringup

Tools and documentation for bringing up Habana Labs Goya HL-1000 AI accelerator cards — especially **engineering samples** with empty SPI flash.

## The Problem

Goya engineering sample cards have unprogrammed SPI flash. The onboard ARC CPU stalls at boot status 2 (`DRAM_RDY`) because there's no preboot firmware to execute. The Linux `habanalabs` driver times out with:

```
habanalabs 0000:03:00.0: CPU boot ready timeout (status = 2)
```

The card never reaches the state where the host driver can send firmware images. No `/dev/hl0`, no inference, no fun.

## The Fix

This repository provides a **userspace SPI flash programmer** that writes preboot firmware directly to the Goya's SPI flash via PCIe BAR0 — no JTAG, no special tools, just Python and root access.

## Quick Start

### 1. Get the firmware

```bash
# Download from Habana vault (Goya-era, v1.1.1)
wget "https://vault.habana.ai/artifactory/debian/bionic/pool/main/h/habanafirmware/habanalabs-firmware-1.1.1-94.amd64.deb"

# Extract
mkdir -p /tmp/goya_fw
dpkg-deb -x habanalabs-firmware-1.1.1-94.amd64.deb /tmp/goya_fw/

# Install for driver use
sudo mkdir -p /lib/firmware/habanalabs/goya/
sudo cp /tmp/goya_fw/lib/firmware/habanalabs/goya/*.itb /lib/firmware/habanalabs/goya/
```

### 2. Run diagnostics (safe, read-only)

```bash
sudo python3 tools/goya_diag.py
```

Expect to see `Boot Status: DRAM_RDY (2)` on an unprogrammed ES card.

### 3. Identify the SPI flash chip

```bash
sudo python3 tools/goya_spi_flash.py flash-id
```

### 4. Program the SPI flash

```bash
# Dry run first
sudo python3 tools/goya_spi_flash.py write \
    --firmware /lib/firmware/habanalabs/goya/goya-boot-fit.itb \
    --dry-run

# Program for real
sudo python3 tools/goya_spi_flash.py write \
    --firmware /lib/firmware/habanalabs/goya/goya-boot-fit.itb
```

### 5. Reload driver and verify

```bash
sudo rmmod habanalabs 2>/dev/null
sudo modprobe habanalabs
dmesg | grep habanalabs
ls -la /dev/hl*
```

The card should now boot past status 2 and become operational.

## Repository Structure

```
goya-bringup/
├── tools/
│   ├── goya_spi_flash.py      # SPI flash programmer (main tool)
│   ├── goya_diag.py           # Read-only diagnostics
│   └── requirements.txt       # No deps — stdlib only
├── reference/
│   ├── register_defs.py       # Complete register map (from driver source)
│   └── boot_status_codes.py   # Boot enums, error bits, status decoder
├── docs/
│   ├── boot-sequence.md       # ARC CPU boot flow explained
│   ├── register-map.md        # SPI + PSOC register reference
│   ├── firmware-guide.md      # How to find firmware on vault.habana.ai
│   ├── pcie-bar-layout.md     # BAR0/BAR4 memory map
│   └── troubleshooting.md     # Common errors and fixes
├── LICENSE                    # MIT
└── README.md                  # This file
```

## Hardware Background

The **Habana Goya HL-1000** is a first-generation AI inference accelerator ASIC designed by Habana Labs (acquired by Intel in 2019, discontinued by Intel in 2024). Key specs:

- 8 TPC (Tensor Processing Core) engines
- 1 MME (Matrix Multiplication Engine)
- 5 DMA channels
- ~50 MB on-chip SRAM
- DDR4 interface
- ARC HS38 management CPU (PSOC)
- PCIe Gen3 x16

The PSOC contains a Synopsys DW_apb_ssi SPI controller connected to a QSPI NOR flash chip that stores the preboot firmware. This SPI controller is accessible from the host via PCIe BAR0 at CFG offset 0xC43000.

## How It Works

The `goya_spi_flash.py` tool:

1. Memory-maps BAR0 via `/sys/bus/pci/devices/.../resource0`
2. Accesses the DW_apb_ssi SPI controller registers in CFG space
3. Performs standard SPI NOR flash operations (RDID, READ, WREN, PP, SE, CE)
4. Programs the preboot firmware into the flash
5. Verifies the written data via read-back comparison

All register offsets were extracted from the `habanalabs-dkms-1.1.1-94` driver source, which contains the complete Goya register map in its header files.

## Dependencies

- Python 3.8+
- Linux kernel with PCIe sysfs support (`/sys/bus/pci/devices/`)
- Root access (for BAR0 mmap)
- No external Python packages

## Safety

- The `diag` and `flash-id` commands are read-only
- All write operations require explicit `YES` confirmation
- `--dry-run` flag available for write/erase commands
- Existing flash contents are backed up before programming
- Every written page is verified via read-back

The worst case with an engineering sample is that you write bad data to a flash that's already empty — a chip erase returns it to the original state.

## Related Resources

- [habanalabs Linux driver](https://github.com/torvalds/linux/tree/master/drivers/accel/habanalabs) — in-tree since kernel 5.1
- [HabanaAI TPC LLVM](https://github.com/HabanaAI/tpc_llvm) — open-source TPC compiler
- [vault.habana.ai](https://vault.habana.ai) — firmware and tool packages

## Contributing

Issues and PRs welcome. If you have Goya cards and want to contribute findings, please open an issue.

## License

MIT — see [LICENSE](LICENSE).
