#include "image.h"
#include "flash.h"
#include "layout.h"

/* Same CRC-32 as zlib, four bits at a time */
static uint32_t crc32(const uint8_t *p, uint32_t len)
{
    static const uint32_t table[16] = {
        0x00000000, 0x1db71064, 0x3b6e20c8, 0x26d930ac,
        0x76dc4190, 0x6b6b51f4, 0x4db26158, 0x5005713c,
        0xedb88320, 0xf00f9344, 0xd6d6a3e8, 0xcb61b38c,
        0x9b64c2b0, 0x86d3d2d4, 0xa00ae278, 0xbdbdf21c,
    };
    uint32_t crc = 0xFFFFFFFF;

    while (len--) {
        crc ^= *p++;
        crc = (crc >> 4) ^ table[crc & 0xF];
        crc = (crc >> 4) ^ table[crc & 0xF];
    }
    return ~crc;
}

int image_check(uint32_t slot, uint32_t size, uint32_t crc)
{
    const uint32_t *vec = (const uint32_t *)slot;

    if (size < 8 || size > IMAGE_MAX || size % 4)
        return 0;
    if (crc32((const uint8_t *)slot, size) != crc)
        return 0;

    /* catches an application linked to the wrong address */
    return vec[0] > RAM_START && vec[0] <= RAM_END &&
           (vec[1] & 1) && vec[1] > APP_ADDR && vec[1] < APP_ADDR + size;
}

int image_valid(uint32_t slot)
{
    const struct image_info *info = IMAGE_INFO(slot);

    return info->magic == IMAGE_MAGIC &&
           image_check(slot, info->size, info->crc);
}

int image_seal(uint32_t slot, uint32_t size, uint32_t crc)
{
    struct image_info info = { size, crc, 0, IMAGE_MAGIC };

    return flash_write((uint32_t)IMAGE_INFO(slot), (uint32_t *)&info,
                       sizeof(info) / 4);
}

int image_install(void)
{
    const struct image_info *info = IMAGE_INFO(SPARE_ADDR);

    return flash_erase(APP_ADDR) &&
           flash_write(APP_ADDR, (const uint32_t *)SPARE_ADDR, info->size / 4) &&
           image_seal(APP_ADDR, info->size, info->crc) &&
           image_valid(APP_ADDR);
}
