# Patch series audit

`patches/xnu/series` carries 20 patches over from the hardware-verified fuxi
port. Each one was written for a different phone on the same SoC, so "it applies
cleanly" is not the question — the question is whether its board assumptions
hold on socrates. Nothing below is reviewed yet.

Method per patch: read the hunk, name the assumption it makes, and record where
that assumption comes from (SoC-level, XNU-level, or fuxi board-level). A
fuxi-board-level assumption either gets re-derived from socrates evidence or the
patch is dropped.

| patch | what it does | assumption class | status |
| --- | --- | --- | --- |
| `armcpu-platform-sleep-hook.patch` | platform sleep hook for ARMCPU | XNU-level | pending |
| `prelinked-corecrypto-start.patch` | corecrypto start ordering in prelinked kernel | XNU-level | pending |
| `socrates-source-storage.patch` | SourceStorage runtime wiring | XNU-level | pending |
| `socrates-jetsam-thread-wake-guard.patch` | jetsam wakeup guard | XNU-level | pending |
| `socrates-shared-region-size.patch` | shared region sizing | memory, board-dependent | pending |
| `socrates-ios27-bringup.patch` | iOS 27 arm64e bring-up core | XNU + SoC | pending |
| `socrates-dyld-pager-source-release.patch` | dyld pager page release | XNU-level | pending |
| `socrates-watchdog-policy.patch` | watchdog policy | XNU-level | pending |
| `socrates-qcom-usb-debug.patch` | DWC3 CDC-ACM debug transport | SoC-level | pending |
| `socrates-cpu-idle.patch` | CPU idle sampling | SoC-level | pending |
| `socrates-staged-apps-union.patch` | staged apps union mount | XNU-level | pending |
| `socrates-8gib-bootstrap-tables.patch` | bootstrap tables for an 8 GiB window | **window size** | pending |
| `socrates-jetsam-floor.patch` | jetsam memory floor | memory, board-dependent | pending |
| `socrates-dataprotect-create.patch` | data-protect class creation | XNU-level | pending |
| `socrates-vmm-present-proc-filter.patch` | vmm-present process filter | XNU-level | pending |
| `socrates-interrupt-masked-off.patch` | interrupt-masked debug disable | XNU-level | pending |
| `socrates-psci-idle.patch` | PSCI idle states | SoC-level | pending |
| `socrates-size-diagnostics.patch` | size diagnostics | XNU-level | pending |
| `socrates-union-one-volume.patch` | single-volume union mount | XNU-level | pending |
| `socrates-bindfs-vol-uuid.patch` | bindfs volume UUID | **volume layout** | pending |

Deliberately absent (Phase 4, they need board firmware first):

- `fuxi-adreno-sandbox.patch`, `fuxi-metal-cache-access.patch`
- `fuxi-amp-edge.patch`, `fuxi-edge-matrix.patch`, `fuxi-edge-prime-cpu.patch`
- `fuxi-audio-hal-mount.patch`, `fuxi-camera-hal-mount.patch`

## The three patches that need a decision before P0.5

1. `socrates-8gib-bootstrap-tables.patch` hardcodes an 8 GiB handoff window.
   If the measured socrates window is smaller (a 4 GiB run, or a 7 GiB one like
   the K60 found), the bootstrap tables must match the measured size.
2. `socrates-bindfs-vol-uuid.patch` and `CONFIG_XNU_OWNER_DATA_VOLUME_UUID`
   must both change to a fresh UUID for this board, or a socrates install and a
   fuxi install on the same host collide.
3. `socrates-shared-region-size.patch` and `socrates-jetsam-floor.patch` both
   assume the 8 GiB window; they follow decision 1.

## Component patches

| patch | note |
| --- | --- |
| `patches/components/ShengUfs-socrates-root.patch` | board-agnostic: selects the root GPT partition by name from the `vermeer-root-partition` boot argument. Carried over unchanged, only renamed. |
| `patches/darwinboot/01-entry-poc-clean.patch` | DarwinBoot entry cache maintenance; applies to the loader, not the board. |