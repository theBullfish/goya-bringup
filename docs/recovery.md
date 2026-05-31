# Recovery — when a previously-working card stops booting

This document covers a different failure mode than the main README. The README
addresses **engineering samples with empty SPI flash** (`Boot Status: DRAM_RDY (2)`).
This doc covers **cards that booted previously but no longer do** — typically
because the on-flash firmware got corrupted or because the kernel-side bootloader
state got into a wedged condition.

## Two recovery paths

1. **`hl-fw-loader -r`** — host-side recovery via Habana's official tool.
   Works when PCIe enumeration still succeeds, the driver still binds
   (or can be coerced to bind), and the issue is firmware-side. This is
   the fast path. Try this first.
2. **SPI flash reprogramming via PCIe BAR0** — fallback when the card is
   completely wedged and `hl-fw-loader` can't proceed. This is the same path
   the main README documents for engineering samples.

## Path 1: `hl-fw-loader -r`

Provided by Habana's `hl-fw-loader` package (installs to `/usr/sbin/hl-fw-loader`).
The `-r` flag updates only the primary image of the new firmware, which is what
you want for recovery — minimizes the surface that can re-wedge mid-flash.

```bash
# Identify the wedged card
lspci -d 1da3: | head

# Recover (defaults to primary image)
sudo hl-fw-loader -r -d <pci-addr>  # e.g. -d 0000:03:00.0

# Or recover all habanalabs devices in the system
sudo hl-fw-loader -r
```

Verify after reload:

```bash
sudo rmmod habanalabs 2>/dev/null
sudo modprobe habanalabs
dmesg | grep -i habanalabs | tail -20
ls -la /dev/hl*
```

You should see the card boot past `DRAM_RDY` (status 2) into the runtime
states. If `/dev/hl0` (or whichever index) appears, the card is recovered.

## Path 2: SPI flash reprogram (when Path 1 fails)

If `hl-fw-loader -r` can't recover the card (returns errors about device
state, or the driver refuses to bind even after reload), fall back to the
SPI flash reprogramming path documented in the main `README.md`. The
`tools/goya_spi_flash.py` programmer doesn't depend on the driver and can
write fresh firmware to the SPI flash directly via BAR0.

Workflow:

1. `sudo python3 tools/goya_diag.py` — confirm current boot status
2. `sudo python3 tools/goya_spi_flash.py flash-id` — read SPI chip ID
3. Backup current flash content:
   ```bash
   sudo python3 tools/goya_spi_flash.py read --output /tmp/flash-backup.bin
   ```
4. Write fresh firmware:
   ```bash
   sudo python3 tools/goya_spi_flash.py write \
       --firmware /lib/firmware/habanalabs/goya/goya-boot-fit.itb
   ```
5. Reload the driver and verify (same as Path 1).

## Hard "do not" list

When troubleshooting, do **not** do the following — they can brick the card
in ways neither recovery path can fix:

- **Do not write to PCI BAR4** on Goya. Reads can hang the host; writes
  have caused machine-check exceptions (MCE) on Optane Persistent Memory
  (same controller family) and similar damage has been observed on
  habanalabs cards.
- **Do not write hardware registers via debugfs** (`/sys/kernel/debug/habanalabs/`
  or equivalent) once the driver is loaded. The driver maintains internal
  state that goes out of sync if you poke the device behind its back, and
  card-level bricking has occurred this way. If you need to manipulate the
  card, do it via the driver's ioctl/uapi or via dedicated firmware images,
  not raw register writes.
- **Do not reset by yanking PCIe**. Use `sudo hl-smi reset` or the
  `/sys/bus/pci/devices/.../reset` interface only when both Habana paths
  have been exhausted, and prefer a clean `rmmod habanalabs` cycle first.

## When to escalate beyond these tools

If both recovery paths fail and the diagnostic tool shows boot status
neither `DRAM_RDY` (2) nor any later run state, the failure is below the
preboot firmware — usually a corrupted PSOC image or a hardware fault
(power-rail, PCB damage, dead SPI chip). At that point the card needs
either CH341A-class out-of-band SPI access or hardware-level repair, and
the userspace tools in this repo can't help.
