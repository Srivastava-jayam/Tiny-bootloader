#ifndef UART_H
#define UART_H

#include <stdint.h>

void uart_init(void);
int uart_poll(void);
void uart_putc(uint8_t c);
void uart_puts(const char *s);
void uart_hex(uint32_t v);
void uart_flush(void);

#endif
