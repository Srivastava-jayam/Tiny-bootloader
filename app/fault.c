#include "crash.h"
#include "layout.h"
#include "regs.h"

__attribute__((used))
static void save_crash(const uint32_t *frame)
{
    uint32_t sp = (uint32_t)frame;

    crash_open();
    CRASH->pc = 0;
    CRASH->lr = 0;
    if (sp >= RAM_START && sp <= RAM_END - 32) {
        CRASH->lr = frame[5];
        CRASH->pc = frame[6];
    }
    CRASH->cfsr = SCB_CFSR;
    CRASH->hfsr = SCB_HFSR;
    CRASH->mmfar = SCB_MMFAR;
    CRASH->bfar = SCB_BFAR;
    CRASH->magic = CRASH_MAGIC;
    system_reset();
}

__attribute__((naked)) void HardFault_Handler(void)
{
    __asm volatile(
        "tst lr, #4\n"
        "ite eq\n"
        "mrseq r0, msp\n"
        "mrsne r0, psp\n"
        "b save_crash\n");
}
