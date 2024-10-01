#include "regs.h"
#include "status.h"
#include "uart.h"

#define LED         5
#define BLINK_MS    500
#define SETTLE_MS   2000

static volatile uint32_t ticks;
static volatile uint32_t samples;

void SysTick_Handler(void)
{
    ticks++;
}

static void __attribute__((noinline)) print_average(uint32_t sum, uint32_t count)
{
    uart_hex(sum / count);
    uart_puts("\r\n");
}

int main(void)
{
    int reported = 0;

    SCB_CCR |= BIT(4);  /* trap divide by zero */

    uart_init();
    GPIOA_MODER = (GPIOA_MODER & ~(3UL << (2 * LED))) | (1UL << (2 * LED));

    SYST_RVR = CPU_HZ / 1000 - 1;
    SYST_CVR = 0;
    SYST_CSR = BIT(2) | BIT(1) | BIT(0);

    uart_puts("app running, u = update, x = crash\r\n");

#ifdef CRASH_AT_BOOT
    print_average(ticks, samples);
#endif

    for (;;) {
        IWDG_KR = 0xAAAA;

        if ((ticks / BLINK_MS) & 1)
            GPIOA_BSRR = BIT(LED);
        else
            GPIOA_BSRR = BIT(LED + 16);

        if (!reported && ticks > SETTLE_MS) {
            status_add(EV_OK);
            uart_puts("boot ok\r\n");
            reported = 1;
        }

        switch (uart_poll()) {
        case 'u':
            status_add(EV_UPDATE);
            system_reset();
        case 'x':
            print_average(ticks, samples);
            break;
        }
    }
}
