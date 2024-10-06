#include "update.h"
#include "flash.h"
#include "image.h"
#include "layout.h"
#include "regs.h"
#include "status.h"
#include "uart.h"

#define ACK         0x06
#define NAK         0x15
#define BLOCK       256
#define TIMEOUT_MS  1000

static int read_bytes(void *dst, uint32_t len)
{
    uint8_t *p = dst;

    while (len--) {
        int c, ms = 0;

        SYST_CVR = 0;
        while ((c = uart_poll()) < 0) {
            if ((SYST_CSR & BIT(16)) && ++ms > TIMEOUT_MS)
                return 0;
        }
        *p++ = c;
    }
    return 1;
}

static const char *receive(void)
{
    static uint32_t block[BLOCK / 4];
    struct { uint32_t magic, size, crc; } head;

    if (!read_bytes(&head, sizeof(head)))
        return "timeout";
    if (head.magic != IMAGE_MAGIC)
        return "not an image";
    if (head.size == 0 || head.size > IMAGE_MAX || head.size % 4)
        return "bad size";
    if (!flash_erase(SPARE_ADDR))
        return "erase failed";
    uart_putc(ACK);

    for (uint32_t off = 0; off < head.size; off += BLOCK) {
        uint32_t len = head.size - off;

        if (len > BLOCK)
            len = BLOCK;
        if (!read_bytes(block, len))
            return "timeout";
        if (!flash_write(SPARE_ADDR + off, block, len / 4))
            return "write failed";
        uart_putc(ACK);
    }

    if (!image_check(SPARE_ADDR, head.size, head.crc))
        return "image check failed";
    if (!image_seal(SPARE_ADDR, head.size, head.crc) || !status_add(EV_COPY))
        return "write failed";
    return 0;
}

void update_mode(void)
{
    const char *err;

    SYST_RVR = CPU_HZ / 1000 - 1;
    SYST_CVR = 0;
    SYST_CSR = BIT(2) | BIT(0);

    uart_puts("update mode\r\n");

    for (;;) {
        switch (uart_poll()) {
        case '?':
            uart_putc(ACK);
            break;
        case 'w':
            err = receive();
            if (err) {
                uart_putc(NAK);
                uart_puts(err);
                uart_puts("\r\n");
                break;
            }
            uart_putc(ACK);
            uart_flush();
            system_reset();
        case 'b':
            status_add(EV_OK);
            uart_putc(ACK);
            uart_flush();
            system_reset();
        }
    }
}
