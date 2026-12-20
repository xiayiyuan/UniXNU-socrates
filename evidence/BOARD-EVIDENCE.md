# socrates board evidence

captured 2026-12-19 23:11:50 +08:00 from ae93e0af (read-only: nothing was written, flashed or rebooted)

## Gate items - read these before touching the phone

| item | value | consequence |
| --- | --- | --- |
| UFS flash vendor | **UNKNOWN** | not a Kioxia/Toshiba part, so the community engineering-ABL path applies to this unit; confirm again with the 婢庢箖宸ュ叿绠?app |
| disk sectors (sda, 4096 B LBAs) |  (0 GiB) | [userdata] LBA bounds in board.toml derive from this |
| panel | not found in dmesg | scanout geometry for the DPU and GOP paths |
| touch controller | not found in dmesg | which touch protocol source feeds.toml pins |

## Blocked by SELinux on a production build

The shell user (uid 2000) is denied these even when the path looks readable, and
adbd refuses root on a `user` build:

```
/sys/firmware/fdt   /proc/device-tree/*   /proc/iomem   /proc/partitions
/proc/cmdline       /proc/bus/input/*     /sys/class/input/*/name
/sys/class/backlight/*   /sys/class/drm/*   /dev/block/by-name/* (read)
dmesg / /proc/kmsg
```

Everything that needs those values comes from an image instead: the DTB inside
`boot.img` (`BOARD_INCLUDE_DTB_IN_BOOTIMG := true`) or
`android_kernel_xiaomi_sm8550-devicetrees`. See `evidence/FINDINGS.md`.

## Files

```
evidence/socrates.fdt        live device tree (input for make-dts.py)
evidence/raw/*.txt           raw read-only captures
evidence/BOARD-EVIDENCE.md   this file
```

## Next

```
python scripts/make-dts.py evidence/socrates.fdt
```

Then fill the REQUIRED_ values in board.toml from evidence/raw/:

- `userdata` `first_lba` / `last_lba`  <- partitions + diskinfo
- the `wlan` node compatible          <- wifi (pci device id)
- `artwork-device-subtype`            <- display, after a real scanout
