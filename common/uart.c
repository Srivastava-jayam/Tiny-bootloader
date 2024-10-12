#include "uart.h"
#include "regs.h"

#define BAUD    115200UL

#define SR_RXNE BIT(5)
#define SR_TC   BIT(6)
#define SR_TXE  BIT(7)

/* USART2 on PA2/PA3 goes to the ST-Link serial port */
void uart_init(void)
{
    RCC_AHB1ENR |= AHB1_GPIOA;
    RCC_APB1ENR |= APB1_USART2;
    (void)RCC_APB1ENR;

    GPIOA_AFRL = (GPIOA_AFRL & ~0xFF00UL) | 0x7700;
    GPIOA_MODER = (GPIOA_MODER & ~0xF0UL) | 0xA0;

    USART2_BRR = (CPU_HZ + BAUD / 2) / BAUD;
    USART2_CR1 = BIT(13) | BIT(3) | BIT(2);
}

int uart_poll(void)
{
    if (USART2_SR & SR_RXNE)
        return USART2_DR & 0xFF;
    return -1;
}

void uart_putc(uint8_t c)
{
    while (!(USART2_SR & SR_TXE))
        ;
    USART2_DR = c;
}

void uart_puts(const char *s)
{
    while (*s)
        uart_putc(*s++);
}

void uart_hex(uint32_t v)
{
    uart_puts("0x");
    for (int shift = 28; shift >= 0; shift -= 4)
        uart_putc("0123456789abcdef"[(v >> shift) & 0xF]);
}

void uart_flush(void)
{
    while (!(USART2_SR & SR_TC))
        ;
}
