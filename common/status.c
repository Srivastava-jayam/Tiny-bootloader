#include "status.h"
#include "flash.h"
#include "layout.h"

#define ENTRIES (STATUS_SIZE / 4)
#define BLANK   0xFFFFFFFFUL

static const volatile uint32_t *const entries = (const uint32_t *)STATUS_ADDR;

void status_read(struct status *st)
{
    st->tries = st->update = st->copy = 0;

    for (uint32_t i = 0; i < ENTRIES; i++) {
        switch (entries[i]) {
        case EV_TRY:
            st->tries++;
            break;
        case EV_OK:
            st->tries = 0;
            break;
        case EV_UPDATE:
            st->update = 1;
            break;
        case EV_WAITING:
            st->update = 0;
            break;
        case EV_COPY:
            st->copy = 1;
            break;
        case EV_DONE:
            st->tries = st->update = st->copy = 0;
            break;
        }
    }
}

int status_add(uint32_t event)
{
    uint32_t n = ENTRIES;

    while (n > 0 && entries[n - 1] == BLANK)
        n--;

    if (n == ENTRIES) {
        if (!flash_erase(STATUS_ADDR))
            return 0;
        n = 0;
    }
    return flash_write(STATUS_ADDR + 4 * n, &event, 1);
}
