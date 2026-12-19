# UniXNU-socrates

UniXNU device support for the **Redmi K60 Pro** (`socrates`, Qualcomm **SM8550** / Snapdragon 8 Gen 2), format 2 device repository.

This is a **skeleton**: the board configuration, the device-tree template, the evidence tooling and the Phase 1 kernel selection exist and resolve against the shared SM8550 layer. Nothing has been built or booted, and every `REQUIRED_` value is unresolved.

## Why this device is a reasonable target

The SoC layer is the mature part of the UniXNU tree. `socrates` shares SM8550 with four ports that already run on hardware:

| port | device | state |
| --- | --- | --- |
| `fuxi` | Xiaomi 13 | iOS 27.0.1 on hardware: SpringBoard, Adreno 740 Metal, Wi-Fi/BT, audio, haptics, 120 Hz DPU |
| `sheng` | Xiaomi Pad 6S Pro | officially maintained; iOS 26.5.2 → 27.0.1 |
| `m2381` | Meizu 20 Classic | iOS 17.7.11 |
| `salami` | OnePlus 11 | SM8550 bring-up |

The board-specific work is therefore the wiring, not the platform: panel/DPU geometry, touch controller, GMU/ZAP firmware and the partition layout.

## Layout

| path | contents |
| --- | --- |
| `board.toml` | board identity, component selection, payload, boot arguments, ADT identity |
| `feeds.toml` | pinned shared SM8550 layer, ShengUfs, USB debug, HID input |
| `configs/socrates_defconfig` | Phase 1 kernel configuration (no touch, no Adreno) |
| `dts/socrates.dts` | board device tree; `socrates-reserved.dtsi` is generated from the captured FDT |
| `patches/` | per-patch XNU series, ShengUfs root policy, DarwinBoot entry |
| `scripts/collect-evidence.ps1` | read-only device inventory + the three gate items |
| `scripts/make-dts.py` | captured FDT → reserved-memory include + memory window candidates (self-testing) |
| `porting.toml` | per-area porting record rendered on unixnu.com |

## Before touching the phone

Three items decide whether this port is worth starting. All three come out of one read-only capture:

```powershell
pwsh -File scripts/collect-evidence.ps1
```

1. **UFS flash vendor.** Kioxia/Toshiba parts brick under the 9008 engineering-ABL path used to obtain fastboot writes on this model family. The script prints the vendor and refuses to continue if it is one of those.
2. **Panel timing.** The panel is 3200×1440. Native 120 Hz scanout needs DSC, so Phase 1 stays on the GOP path.
3. **Touch controller.** It is not fuxi's STM FingerTip part. Without its IC and bus address there is no input.

Then:

```powershell
python scripts/make-dts.py evidence/socrates.fdt
```

which writes `dts/socrates-reserved.dtsi` and `evidence/memory-window.json`, and prints the memory node to paste into `dts/socrates.dts`. The XNU window must be one contiguous unreserved interval of at most 8 GiB: a window over a firmware reservation resets the phone with no panic.

## Host checks (no phone, no build)

```sh
python scripts/check-required.py                                  # every unresolved board input, ordered by phase
python scripts/make-dts.py --selftest                             # FDT parser, reservation subtraction, window choice
python scripts/verify-components.py --unixnu ../UniXNU            # selection against the component catalog
```

All three run today. `check-required.py` exits non-zero until the skeleton is
finished, which is the intended state.

## Building

A `UniXNU` checkout must sit next to this repository (`[package] unixnu = "../UniXNU"`):

```sh
scripts/package.sh --check --os ios-27.0.1-24A446-v57ap   # pins, profiles, patches; stops before building
scripts/package.sh --os ios-27.0.1-24A446-v57ap --uefi ../uefi-socrates
```

The firmware repository does not exist yet; `board.toml` names `Platforms/Xiaomi/socratesPkg/socrates.dsc` as the target.

Read the [UniXNU porting documentation](https://unixnu.com/porting/), the [device repository specification](https://unixnu.com/porting/device-repository) and [the ports record guide](https://unixnu.com/porting/records) before changing anything.

## Order of work

See [`docs/PORTING-PLAN.md`](docs/PORTING-PLAN.md) for the staged gates and [`docs/PATCH-AUDIT.md`](docs/PATCH-AUDIT.md) for the per-patch review that has to happen before the inherited series is trusted.