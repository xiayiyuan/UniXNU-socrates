/*
 * socrates Phase 1 link stubs.
 *
 * The XNU patches and the board probes inherited from the fuxi port reference
 * symbols that only fuxi's late touch, battery, backlight, camera and haptics
 * archives define. Until each subsystem is ported, this translation unit
 * provides strong fallbacks so the kernel links and the memory window plus the
 * UEFI hand-off can be validated on hardware.
 *
 * These definitions are strong on purpose. On an arm64e -fixup_chains kernel
 * link, a non-hidden weak definition (N_WEAK_DEF) referenced through an
 * authenticated pointer makes ld emit a DYLD_CHAINED_IMPORT entry, which
 * XnuPrelink rejects. None of these symbols has a strong owner in the socrates
 * archive set, so there is nothing else to resolve the weak definition against.
 * native_ufs_root_diagnostics stays weak: ShengUfs supplies its strong
 * definition through patches/components/ShengUfs-socrates-root.patch and the
 * weak copy here is only the fallback when that archive is not linked.
 *
 * Replace each one as its subsystem lands:
 *   armcpu_blackbox / armcpu_sample  -> ArmCpu telemetry
 *   fuxi_latch_count                 -> display latch counter (DPU)
 *   native_adsp_stats                -> ADSP probe
 *   native_gpu_addon_stage           -> Adreno addon
 *   native_ufs_root_diagnostics      -> ShengUfs root policy patch
 *   fuxi_backlight_display_power     -> fuxi backlight
 *   fuxi_cam_sensor_probe            -> fuxi camera sensor
 *   fuxi_haptics_probe               -> fuxi haptics
 *   fuxi_touch_hold_ms               -> fuxi touch timing
 *   native_battery_stats             -> fuxi battery probe
 *   native_hid_input_events          -> fuxi HID input probe
 *   native_hid_input_probe           -> fuxi HID input
 *   native_legacy_panel_off          -> fuxi legacy display panel state
 *   native_touch_probe               -> fuxi touch
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ArmCpu telemetry: a register window and an 8 x 16 sample matrix. */
volatile uint64_t *volatile armcpu_blackbox;
volatile uint64_t armcpu_sample[8][16];

/* Display latch counter; nothing increments it until a display driver exists. */
uint32_t fuxi_latch_count;

/* ADSP statistics: [0] state, [2] irq count, [15] resource count. */
volatile int32_t native_adsp_stats[16];

/* 0 = addon not ready. WifiFirmware.c and BluetoothFirmware.c return EAGAIN
 * while it is below 1, so the radio firmware readers stay closed. */
volatile int native_gpu_addon_stage;

/* Root diagnostics formatter: 0 means "no extra detail". */
__attribute__((weak)) int
native_ufs_root_diagnostics(char *buffer, size_t capacity, const char *reason)
{
	(void)buffer;
	(void)capacity;
	(void)reason;
	return 0;
}

/* QcomIris video probe: package/VideoProbe.cpp in fuxi's touch archive defines
 * it; socrates does not build that archive and the legacy display probe calls
 * it only when sheng-video is enabled. */
void sheng_video_probe(void)
{
}

/* fuxi's touch/battery/backlight/camera/haptics archive is not built on
 * socrates. Keep its probe entry points and counters as no-ops so the
 * inherited display and power probes link; a real port replaces them. */
volatile uint32_t fuxi_touch_hold_ms = 250;
volatile int32_t native_battery_stats[16];
volatile uint32_t native_hid_input_events[8];
volatile uint32_t native_legacy_panel_off;

void
fuxi_backlight_display_power(bool on)
{
	(void)on;
}

void fuxi_cam_sensor_probe(void)
{
}

void fuxi_haptics_probe(void)
{
}

void native_hid_input_probe(void)
{
}

void native_touch_probe(void)
{
}
