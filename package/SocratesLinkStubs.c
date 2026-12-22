/*
 * socrates Phase 1 link stubs.
 *
 * The XNU patches and the board probes inherited from the fuxi port reference
 * symbols that only fuxi's late touch, battery, backlight, camera and haptics
 * archives define. Until each subsystem is ported, this translation unit
 * provides weak fallbacks so the kernel links and the memory window plus the
 * UEFI hand-off can be validated on hardware.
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
__attribute__((weak)) volatile uint64_t *volatile armcpu_blackbox;
__attribute__((weak)) volatile uint64_t armcpu_sample[8][16];

/* Display latch counter; nothing increments it until a display driver exists. */
__attribute__((weak)) uint32_t fuxi_latch_count;

/* ADSP statistics: [0] state, [2] irq count, [15] resource count. */
__attribute__((weak)) volatile int32_t native_adsp_stats[16];

/* 0 = addon not ready. WifiFirmware.c and BluetoothFirmware.c return EAGAIN
 * while it is below 1, so the radio firmware readers stay closed. */
__attribute__((weak)) volatile int native_gpu_addon_stage;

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
__attribute__((weak)) void sheng_video_probe(void)
{
}

/* fuxi's touch/battery/backlight/camera/haptics archive is not built on
 * socrates. Keep its probe entry points and counters as weak no-ops so the
 * inherited display and power probes link; a real port overrides them. */
__attribute__((weak)) volatile uint32_t fuxi_touch_hold_ms = 250;
__attribute__((weak)) volatile int32_t native_battery_stats[16];
__attribute__((weak)) volatile uint32_t native_hid_input_events[8];
__attribute__((weak)) volatile uint32_t native_legacy_panel_off;

__attribute__((weak)) void
fuxi_backlight_display_power(bool on)
{
	(void)on;
}

__attribute__((weak)) void fuxi_cam_sensor_probe(void)
{
}

__attribute__((weak)) void fuxi_haptics_probe(void)
{
}

__attribute__((weak)) void native_hid_input_probe(void)
{
}

__attribute__((weak)) void native_touch_probe(void)
{
}
