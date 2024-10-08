#ifndef LAYOUT_H
#define LAYOUT_H

#include <stdint.h>

#define STATUS_ADDR     0x08008000UL
#define STATUS_SIZE     0x4000UL
#define APP_ADDR        0x08020000UL
#define SPARE_ADDR      0x08040000UL
#define SLOT_SIZE       0x20000UL

#define RAM_START       0x20000000UL
#define RAM_END         0x20020000UL

/* Sits in the last 16 bytes of a slot, magic is written last. */
struct image_info {
    uint32_t size;
    uint32_t crc;
    uint32_t reserved;
    uint32_t magic;
};

#define IMAGE_MAGIC     0x31544254UL
#define IMAGE_MAX       (SLOT_SIZE - sizeof(struct image_info))
#define IMAGE_INFO(s)   ((const struct image_info *)((s) + IMAGE_MAX))

#endif
