#ifndef STATUS_H
#define STATUS_H

#include <stdint.h>

/* Same number of set bits in each, so a half-written one can't pass for another */
#define EV_TRY      0xA5A50001UL
#define EV_OK       0xA5A50002UL
#define EV_UPDATE   0xA5A50004UL
#define EV_WAITING  0xA5A50008UL
#define EV_COPY     0xA5A50010UL
#define EV_DONE     0xA5A50020UL

struct status {
    int tries;
    int update;
    int copy;
};

void status_read(struct status *st);
int status_add(uint32_t event);

#endif
