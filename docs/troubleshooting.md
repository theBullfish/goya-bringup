# Troubleshooting Guide

## Common Errors

### "CPU boot ready timeout (status = 2)"

```
habanalabs 0000:03:00.0: CPU boot ready timeout (status = 2)
```

**Cause**: The ARC CPU completed DRAM initialization (status 2 = `DRAM_RDY`) but
cannot proceed further. This happens on engineering sample cards with empty SPI flash —
there is no preboot firmware for the ARC to execute.

**Fix**: Program the SPI flash with preboot firmware using `goya_spi_flash.py`:
```bash
sudo python3 tools/goya_spi_flash.py write \
    --firmware /lib/firmware/habanalabs/goya/goya-boot-fit.itb
```

Then reload the driver:
```bash
sudo rmmod habanalabs
sudo modprobe habanalabs
```

### "No such device" on driver bind

```
echo 0000:03:00.0 > /sys/bus/pci/drivers/habanalabs/bind
bash: echo: write error: No such device
```

**Cause**: The driver already attempted to probe this device and failed (e.g., due to
the boot timeout above). The driver has internally blacklisted the device for this
session.

**Fix**: Reload the driver module entirely:
```bash
sudo rmmod habanalabs
sudo modprobe habanalabs
```

Or reboot the machine.

### Device shows as disabled (enable = 0)

```bash
cat /sys/bus/pci/devices/0000:03:00.0/enable
0
```

**Cause**: The PCI device was not enabled at boot, possibly because the driver probe
failed or the BIOS didn't enable it.

**Fix**:
```bash
echo 1 | sudo tee /sys/bus/pci/devices/0000:03:00.0/enable
```

### /dev/hl0 does not exist

**Cause**: The habanalabs driver either isn't loaded or failed to complete device init.

**Check**:
```bash
# Is the driver loaded?
lsmod | grep habanalabs

# Is the device detected?
lspci -d 1da3:

# What does dmesg say?
dmesg | grep habanalabs
```

**Common reasons**:
- Driver not loaded → `sudo modprobe habanalabs`
- Boot timeout → fix SPI flash (see above)
- Driver bound but device stuck → check `dmesg` for specific error

### SPI controller reads all zeros

Running `goya_diag.py` shows `SSI_VERSION_ID = 0x00000000`.

**Cause**: The SPI controller may be clock-gated. When the PSOC enters a low-power
state or the boot FSM hasn't enabled the SPI block, its registers read as zero.

**Things to try**:
1. Check `SPI_MEM_EN` register (CFG offset 0xC4B040):
   ```bash
   sudo python3 tools/goya_diag.py -v
   ```
2. The SPI controller may need to be ungated via the PSOC clock enable registers
3. Ensure the PCI device is enabled (`enable = 1`)
4. Try a PCI device reset:
   ```bash
   echo 1 > /sys/bus/pci/devices/0000:03:00.0/reset
   ```

### SPI flash JEDEC ID reads FF FF FF

```
JEDEC ID: FF FF FF
WARNING: All 0xFF — no flash chip detected or CS not connected
```

**Possible causes**:
1. SPI controller not properly initialized (check version ID first)
2. Slave select not asserted (SER register)
3. Baud rate too fast (try increasing BAUDR divisor)
4. The flash chip is physically absent or damaged
5. CS line routing issue on the PCB

### SPI flash JEDEC ID reads 00 00 00

**Possible causes**:
1. SPI controller clock is not running
2. BAUDR set to 0 (invalid — must be >= 2)
3. SPI MISO line stuck low

### mmap fails with "Operation not permitted"

**Cause**: IOMMU is blocking direct BAR access.

**Fix options**:
1. Run with root: `sudo python3 goya_spi_flash.py ...`
2. Disable IOMMU: add `iommu=off` to kernel boot parameters
3. Use vfio-pci for managed access:
   ```bash
   echo "1da3 0001" > /sys/bus/pci/drivers/vfio-pci/new_id
   echo 0000:03:00.0 > /sys/bus/pci/drivers/habanalabs/unbind
   echo 0000:03:00.0 > /sys/bus/pci/drivers/vfio-pci/bind
   ```

### Write verification failures

If `goya_spi_flash.py write` reports verification failures:

1. **Single scattered failures**: May indicate marginal SPI timing. Try a slower
   baud rate by modifying BAUDR in the tool.
2. **Consistent failures at same address**: Possible bad flash sector. Try erasing
   and reprogramming. If persistent, the flash chip may have bad blocks.
3. **All verification fails**: SPI write may not be working at all. Check that
   WREN (Write Enable) is succeeding by reading the status register.

## Diagnostic Commands

### Quick system check
```bash
# Find Goya on PCI bus
lspci -d 1da3: -vvv

# Check driver status
lsmod | grep habanalabs
ls -la /dev/hl*

# Read dmesg for habanalabs messages
dmesg | grep -i habana

# Run diagnostics tool
sudo python3 tools/goya_diag.py -v
```

### Read boot status directly
```bash
# Using devmem2 (from devmem2 package)
# First find BAR0 base address from lspci
sudo devmem2 0x78CC4B300 w  # BAR0_base + 0xCC4B300

# Or use setpci to read PCI config space
sudo setpci -s 03:00.0 10.L  # BAR0 base address register
```

### Reset the device
```bash
# Soft reset via PCI
echo 1 | sudo tee /sys/bus/pci/devices/0000:03:00.0/reset

# Remove and rescan
echo 1 | sudo tee /sys/bus/pci/devices/0000:03:00.0/remove
echo 1 | sudo tee /sys/bus/pci/rescan

# Full driver cycle
sudo rmmod habanalabs
sudo modprobe habanalabs
```
