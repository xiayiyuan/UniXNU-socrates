// SPDX-License-Identifier: BSD-2-Clause-Patent
// Xiaomi 13 (fuxi, SM8550) platform sleep board hook for UniXNU ArmCpu (platform-sleep=1).
// Registers PMK8550 power button (PDC pin 1 -> GIC SPI 481, INTID 513) and ST FTM5 touch IRQ
// (TLMM summary -> GIC SPI 208, INTID 240) as GICD wake sources so the boot core sleeps in WFI
// while secondary cores are off via PSCI CPU_OFF, waking cleanly on power key press or screen tap.
#include <IOKit/IOLib.h>
#include <stdint.h>

extern "C" {
#include "ArmCpuSleep.h"
#include "FuxiTouchBoard.h"
}

extern "C" int armcpu_sleep_register(const struct armcpu_sleep_board *board) __attribute__((weak_import));
extern "C" int fuxi_buttons_sleep_should_wake(void);
extern "C" int fuxi_touch_sleep_should_wake(void);

// [0] state (0 unused, 1 registered, negative error), [1] prepares, [2] restores,
// [3] button wakes, [4] touch wakes, [5] rejected checks, [6] last wake intid
extern "C" { volatile int32_t native_sleep_board_stats[7]; }

namespace {
constexpr uint32_t kButtonsWakeIntid = 32u + 481u;                      // PMK8550 PON / PM8550 GPIO via PDC pin 1
constexpr uint32_t kTouchWakeIntid = 32u + FTB_TLMM_SUMMARY_GIC_SPI;    // ST FTM5 touch TLMM GPIO 25

const uint32_t kFuxiWakeSpis[] = {
    kButtonsWakeIntid,
    kTouchWakeIntid,
};

void fuxiSleepPrepare(void) {
    native_sleep_board_stats[1] = native_sleep_board_stats[1] + 1;
}

int fuxiSleepShouldWake(uint32_t intid) {
    if (intid == kButtonsWakeIntid) {
        if (fuxi_buttons_sleep_should_wake()) {
            native_sleep_board_stats[3] = native_sleep_board_stats[3] + 1;
            native_sleep_board_stats[6] = static_cast<int32_t>(intid);
            return 1;
        }
        native_sleep_board_stats[5] = native_sleep_board_stats[5] + 1;
        return 0;
    }
    if (intid == kTouchWakeIntid) {
        if (fuxi_touch_sleep_should_wake()) {
            native_sleep_board_stats[4] = native_sleep_board_stats[4] + 1;
            native_sleep_board_stats[6] = static_cast<int32_t>(intid);
            return 1;
        }
        native_sleep_board_stats[5] = native_sleep_board_stats[5] + 1;
        return 0;
    }
    native_sleep_board_stats[5] = native_sleep_board_stats[5] + 1;
    return 0;
}

void fuxiSleepRestore(void) {
    native_sleep_board_stats[2] = native_sleep_board_stats[2] + 1;
}

const struct armcpu_sleep_board kFuxiSleepBoard = {
    .prepare = fuxiSleepPrepare,
    .should_wake = fuxiSleepShouldWake,
    .restore = fuxiSleepRestore,
    .wake_spis = kFuxiWakeSpis,
    .wake_spi_count = sizeof(kFuxiWakeSpis) / sizeof(kFuxiWakeSpis[0]),
    .tick = nullptr,
    .tick_s = 0,
};
}  // namespace

extern "C" void fuxi_sleep_probe(void) {
    if (!armcpu_sleep_register) {
        native_sleep_board_stats[0] = -1;
        return;
    }
    const int rc = armcpu_sleep_register(&kFuxiSleepBoard);
    if (rc == 0) {
        native_sleep_board_stats[0] = 1;
        printf("[fuxi-sleep] registered SM8550 platform sleep board (wake INTIDs: %u buttons, %u touch)\n",
               kButtonsWakeIntid, kTouchWakeIntid);
    } else {
        native_sleep_board_stats[0] = -rc;
    }
}
