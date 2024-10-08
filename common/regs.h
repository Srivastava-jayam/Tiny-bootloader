#ifndef REGS_H
#define REGS_H

#include <stdint.h>

#define REG(addr)       (*(volatile uint32_t *)(addr))
#define BIT(n)          (1UL << (n))

#define RCC_AHB1RSTR    REG(0x40023810)
#define RCC_APB1RSTR    REG(0x40023820)
#define RCC_AHB1ENR     REG(0x40023830)
#define RCC_APB1ENR     REG(0x40023840)
#define AHB1_GPIOA      BIT(0)
#define AHB1_GPIOC      BIT(2)
#define AHB1_BKPSRAM    BIT(18)
#define APB1_USART2     BIT(17)
#define APB1_PWR        BIT(28)

#define GPIOA_MODER     REG(0x40020000)
#define GPIOA_BSRR      REG(0x40020018)
#define GPIOA_AFRL      REG(0x40020020)
#define GPIOC_IDR       REG(0x40020810)

#define USART2_SR       REG(0x40004400)
#define USART2_DR       REG(0x40004404)
#define USART2_BRR      REG(0x40004408)
#define USART2_CR1      REG(0x4000440C)

#define FLASH_KEYR      REG(0x40023C04)
#define FLASH_SR        REG(0x40023C0C)
#define FLASH_CR        REG(0x40023C10)

#define PWR_CR          REG(0x40007000)
#define PWR_CSR         REG(0x40007004)

#define IWDG_KR         REG(0x40003000)
#define IWDG_PR         REG(0x40003004)
#define IWDG_RLR        REG(0x40003008)
#define IWDG_SR         REG(0x4000300C)

#define SYST_CSR        REG(0xE000E010)
#define SYST_RVR        REG(0xE000E014)
#define SYST_CVR        REG(0xE000E018)
#define NVIC_ICER(n)    REG(0xE000E180 + 4 * (n))
#define NVIC_ICPR(n)    REG(0xE000E280 + 4 * (n))
#define SCB_ICSR        REG(0xE000ED04)
#define SCB_VTOR        REG(0xE000ED08)
#define SCB_AIRCR       REG(0xE000ED0C)
#define SCB_CCR         REG(0xE000ED14)
#define SCB_CFSR        REG(0xE000ED28)
#define SCB_HFSR        REG(0xE000ED2C)
#define SCB_MMFAR       REG(0xE000ED34)
#define SCB_BFAR        REG(0xE000ED38)

#define CPU_HZ          16000000UL

static inline void __attribute__((noreturn)) system_reset(void)
{
    __asm volatile("dsb");
    SCB_AIRCR = 0x05FA0004;
    __asm volatile("dsb");
    for (;;)
        ;
}

#endif
