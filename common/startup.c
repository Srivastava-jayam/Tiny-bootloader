#include "regs.h"

extern uint32_t _estack, _sidata, _sdata, _edata, _sbss, _ebss;

int main(void);

void Reset_Handler(void)
{
    uint32_t *src = &_sidata;

    for (uint32_t *p = &_sdata; p < &_edata; )
        *p++ = *src++;
    for (uint32_t *p = &_sbss; p < &_ebss; )
        *p++ = 0;

    main();
    system_reset();
}

void Default_Handler(void)
{
    system_reset();
}

void __attribute__((weak, alias("Default_Handler"))) NMI_Handler(void);
void __attribute__((weak, alias("Default_Handler"))) HardFault_Handler(void);
void __attribute__((weak, alias("Default_Handler"))) SysTick_Handler(void);

typedef void (*handler_t)(void);

__attribute__((section(".vectors"), used))
const handler_t vectors[16 + 97] = {
    (handler_t)&_estack,
    Reset_Handler,
    NMI_Handler,
    HardFault_Handler,
    HardFault_Handler,
    HardFault_Handler,
    HardFault_Handler,
    [11] = Default_Handler,
    [12] = Default_Handler,
    [14] = Default_Handler,
    [15] = SysTick_Handler,
    [16 ... 112] = Default_Handler,
};
