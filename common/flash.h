#ifndef FLASH_H
#define FLASH_H

#include <stdint.h>

int flash_erase(uint32_t addr);
int flash_write(uint32_t addr, const uint32_t *src, uint32_t words);

#endif
