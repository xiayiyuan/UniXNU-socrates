# socrates porting plan

Redmi K60 Pro (`socrates`, SM8550). Staged so that every gate is observable on
the device, and so a failure names the stage that failed instead of the stage
further down the stack.

Nothing here is verified. This document is the plan the repository skeleton was
built against.

## Reference facts carried over from fuxi (Xiaomi 13, same SM8550)

| fact | value | trust |
| --- | --- | --- |
| SoC windows | `ufshc@1d84000`, `ufsphy@1d80000`, `apps-smmu@15000000` stream `0x60`, GCC `0x100000` | SoC-level, platform-identical |
| CPU topology | 3×A510 + 4×A715/A710 + 1×X3, flat MPIDR `0x000..0x700` | SoC-level, platform-identical |
| GIC | GICv3 at `0x17000000` | SoC-level |
| DPU | DPU 9.x, SSPP VIG0-3 / DMA0-5, CTL0-3 | SoC-level |
| GPU | Adreno 740, GMU + GPU SMMU `0x03da0000` | SoC-level |
| memory window | **not** carried over — fuxi's `0x8c0004000` is Xiaomi-13 DRAM | board-specific, must be measured |
| touch | **not** carried over — fuxi is STM FTS over SPI | board-specific |
| panel | **not** carried over — fuxi is 1080×2400 command mode, socrates is 3200×1440 | board-specific |
| charger / amplifier / haptics | fuxi-specific PMIC and codec wiring | board-specific |

## Gates

### P0 — inventory (host only, no writes)

Deliverables: `evidence/socrates.fdt`, `evidence/raw/*.txt`, `evidence/BOARD-EVIDENCE.md`,
`evidence/memory-window.json`, a filled `dts/socrates-reserved.dtsi`.

```powershell
pwsh -File scripts/collect-evidence.ps1
python scripts/make-dts.py evidence/socrates.fdt
```

Pass: the three gate items are known, the FDT parses, a window of at least 4 GiB
is found. Stop immediately if the flash vendor is Kioxia or Toshiba.

### P0.5 — host build

```sh
scripts/package.sh --check --os ios-27.0.1-24A446-v57ap
```

Pass: every pin resolves, every selected component has a record, the patch series
applies to a clean XNU checkout, `unixnu status` reports the intended order.
Fail here is a configuration problem, not a hardware problem — fix it before
flashing anything.

### P1 — UEFI on the phone

Firmware comes from `uefi-socrates` (fork of the Mu-Silicium tree behind
`uefi-fuxi`). Boot it with `fastboot boot` only; nothing is flashed.

Pass: UEFI BDS menu on screen, `SimpleFbDxe` publishes a mode list, `memmap`
runs, UFS enumerates and the GPT reads back with the expected `userdata` bounds.

Read `evidence/raw/partitions.txt` before trusting any LBA. The unixnu partition
is created later by shrinking F2FS online in recovery
(`UniXNU/scripts/dual_sys/partition.py`), with a TWRP built from the LineageOS
`socrates` device tree.

### P2 — XNU reaches launchd

Pass: `DarwinBoot` hands off, XNU prints its banner, `bsd_init` runs, launchd is
PID 1 and the boot page reports root mounts. A kernel console or panic screen is
**not** a pass.

Expected first failures, in the order fuxi hit them: AMFI page-shift binding,
`use_contiguous_hint`, PTE contiguous invariant, watchdog, root policy
authentication. Each has a boot argument or a patch already in the series; the
job is to confirm the failure mode matches before applying the fix.

### P3 — interactive panel

CPU presentation into the GOP framebuffer first (`offline-legacy-*`,
`CONFIG_XNU_NATIVE_LEGACY_DISPLAY=y`, no GPU). Then backlight, then touch.

Pass: a known frame with correct geometry and colours, then a tap that lands on
the tapped control, with rotation and edge mapping correct and no stuck contact.

The panel is `qcom,mdss_dsi_m11_42_02_0a_dsc_cmd` — **DSC compressed, command
mode** — with a native 1440×3200 and a published 1080×2400 scaling mode (density
540 vs 405). Measured from the kernel command line and the vendor display config,
not inferred. So:

- Phase 1 scans out at **1080×2400**, the same geometry fuxi proved, and keeps
  `artwork-device-subtype = 2436`.
- Native 1440p120 is a Phase 3 target and needs the DSC path, not a bigger
  uncompressed plane. Because the panel is command-mode DSC like fuxi's, this is a
  configuration problem rather than a bandwidth wall.

### P4 — GPU

`Adreno740` + `AdrenoMetal`, board ZAP firmware from this model's vendor image,
GMU/GPU SMMU votes prepared per board. A test-key-signed `a740_zap.mbn` does not
initialize (fuxi proved this): the signer must be the vendor root.

Pass: accelerator publishes, mappings complete, render server composites through
the GPU, `fb-gpu=1` replaces CPU presentation.

### P5 — radios, audio, power

Wi-Fi/BT part number first (the `wlan` node name is load-bearing for wifid's
device-tree condition), then audio routing, then charge reporting.

## Bootloader route

The elden reference in the community posts uses a **Lenovo** ABL and an
AVB-independent path. That does not transfer to Xiaomi ABL. On this model family
the route is:

1. QDLoader 9008 driver, enter 9008 (engineering cable, or a fastboot-to-EDL tool).
2. Load the unsigned engineering bootloader, flash an engineering ABL.
3. The engineering ABL gives fastboot write and boot authority.
4. `fastboot boot <payload>.img` — boot only, never flash on the first attempt.

Hard stop: **Kioxia / Toshiba UFS bricks on step 2.** Verify the flash vendor with
the 澎湃工具箱 app and with `scripts/collect-evidence.ps1` before step 1.

## Open questions this plan cannot answer

- Whether the K60 Pro panel exposes a command-mode or video-mode DSI path, and
  whether its DSC block is reachable from the DPU driver.
- Whether the model uses WCN7850 (fuxi's part) or a different WCN variant.
- Which touch IC, and whether an existing ShengHidInput protocol source covers it.
- Whether the vendor image's `a740_zap.mbn` carries a production signer on this SKU.

Each becomes answerable at P0 with the capture script.