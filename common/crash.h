#ifndef CRASH_H
#define CRASH_H

#include <stdint.h>

#define CRASH_MAGIC 0xDEADC0DEUL

struct crash {
    uint32_t magic;
    uint32_t pc;
    uint32_t lr;
    uint32_t cfsr;
    uint32_t hfsr;
    uint32_t mmfar;
    uint32_t bfar;
};

/* Start of backup SRAM */
#define CRASH ((volatile struct crash *)0x40024000)

void crash_open(void);

#endif
