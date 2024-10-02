#include "crash.h"
#include "image.h"
#include "layout.h"
#include "regs.h"
#include "status.h"
#include "uart.h"
#include "update.h"

#define MAX_TRIES   3

static int button_held(void)
{
    RCC_AHB1ENR |= AHB1_GPIOC;
    (void)RCC_AHB1ENR;
    return !(GPIOC_IDR & BIT(13));
}

static void print_reg(const char *name, uint32_t value)
{
    uart_puts(name);
    uart_hex(value);
}

static void print_crash(void)
{
    if (CRASH->magic != CRASH_MAGIC)
        return;

    print_reg("last crash: pc ", CRASH->pc);
    print_reg(" lr ", CRASH->lr);
    print_reg("\r\n  cfsr ", CRASH->cfsr);
    print_reg(" hfsr ", CRASH->hfsr);
    print_reg(" mmfar ", CRASH->mmfar);
    print_reg(" bfar ", CRASH->bfar);
    uart_puts("\r\n");
}

/* About 4 seconds, the application has to keep feeding it */
static void start_watchdog(void)
{
    IWDG_KR = 0xCCCC;
    IWDG_KR = 0x5555;
    IWDG_PR = 4;
    IWDG_RLR = 2000;
    while (IWDG_SR)
        ;
    IWDG_KR = 0xAAAA;
}

static void __attribute__((noreturn)) start_app(void)
{
    const uint32_t *vec = (const uint32_t *)APP_ADDR;

    uart_flush();
    __asm volatile("cpsid i");

    SYST_CSR = 0;
    SCB_ICSR = BIT(25);
    for (int i = 0; i < 4; i++) {
        NVIC_ICER(i) = 0xFFFFFFFF;
        NVIC_ICPR(i) = 0xFFFFFFFF;
    }

    RCC_APB1RSTR = APB1_USART2;
    RCC_AHB1RSTR = AHB1_GPIOA | AHB1_GPIOC;
    RCC_APB1RSTR = 0;
    RCC_AHB1RSTR = 0;
    RCC_APB1ENR &= ~(APB1_USART2 | APB1_PWR);
    RCC_AHB1ENR &= ~(AHB1_GPIOA | AHB1_GPIOC | AHB1_BKPSRAM);

    SCB_VTOR = APP_ADDR;
    __asm volatile(
        "dsb\n"
        "isb\n"
        "msr msp, %0\n"
        "cpsie i\n"
        "bx %1\n"
        : : "r"(vec[0]), "r"(vec[1]));
    __builtin_unreachable();
}

int main(void)
{
    struct status st;

    uart_init();
    crash_open();
    uart_puts("\r\ntiny-bootloader\r\n");
    print_crash();

    status_read(&st);

    if ((st.copy || !image_valid(APP_ADDR)) && image_valid(SPARE_ADDR)) {
        uart_puts("copying\r\n");
        if (image_install() && status_add(EV_DONE)) {
            CRASH->magic = 0;
            uart_flush();
            system_reset();
        }
        uart_puts("copy failed\r\n");
    }

    if (st.update)
        status_add(EV_WAITING);
    if (st.tries >= MAX_TRIES)
        uart_puts("too many failed boots\r\n");

    if (st.update || st.tries >= MAX_TRIES || button_held() ||
        !image_valid(APP_ADDR))
        update_mode();

    status_add(EV_TRY);
    start_watchdog();
    start_app();
}
