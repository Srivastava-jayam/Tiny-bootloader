#ifndef IMAGE_H
#define IMAGE_H

#include <stdint.h>

int image_check(uint32_t slot, uint32_t size, uint32_t crc);
int image_valid(uint32_t slot);
int image_seal(uint32_t slot, uint32_t size, uint32_t crc);
int image_install(void);

#endif
