#include "crash.h"
#include "regs.h"

void crash_open(void)
{
    RCC_APB1ENR |= APB1_PWR;
    (void)RCC_APB1ENR;
    PWR_CR |= BIT(8);
    RCC_AHB1ENR |= AHB1_BKPSRAM;
    (void)RCC_AHB1ENR;
    PWR_CSR |= BIT(9);
}
