#include "flash.h"
#include "regs.h"

#define SR_ERRORS   0x1F2UL
#define SR_BSY      BIT(16)
#define CR_PG       BIT(0)
#define CR_SER      BIT(1)
#define CR_SNB(n)   ((n) << 3)
#define CR_WORD     (2UL << 8)
#define CR_STRT     BIT(16)
#define CR_LOCK     BIT(31)

static void unlock(void)
{
    if (FLASH_CR & CR_LOCK) {
        FLASH_KEYR = 0x45670123;
        FLASH_KEYR = 0xCDEF89AB;
    }
    FLASH_SR = SR_ERRORS;
}

static int wait(void)
{
    while (FLASH_SR & SR_BSY)
        ;
    return !(FLASH_SR & SR_ERRORS);
}

/* 4 x 16 KB, 1 x 64 KB, then 128 KB sectors */
static uint32_t sector(uint32_t addr)
{
    uint32_t off = addr - 0x08000000;

    if (off < 0x10000)
        return off / 0x4000;
    return 4 + off / 0x20000;
}

int flash_erase(uint32_t addr)
{
    int ok;

    unlock();
    FLASH_CR = CR_WORD | CR_SER | CR_SNB(sector(addr));
    FLASH_CR |= CR_STRT;
    __asm volatile("dsb");
    ok = wait();
    FLASH_CR = CR_LOCK;
    return ok;
}

int flash_write(uint32_t addr, const uint32_t *src, uint32_t words)
{
    int ok = 1;

    unlock();
    FLASH_CR = CR_WORD | CR_PG;
    while (words-- && ok) {
        REG(addr) = *src;
        __asm volatile("dsb");
        ok = wait() && REG(addr) == *src;
        addr += 4;
        src++;
    }
    FLASH_CR = CR_LOCK;
    return ok;
}
