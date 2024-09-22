PREFIX ?= arm-none-eabi-
PYTHON ?= python

CC      = $(PREFIX)gcc
OBJCOPY = $(PREFIX)objcopy
SIZE    = $(PREFIX)size

CFLAGS  = -mcpu=cortex-m4 -mthumb -std=gnu11 -Og -g -Wall -Wextra -Icommon
CFLAGS += -ffunction-sections -fdata-sections -ffreestanding
LDFLAGS = -nostartfiles --specs=nano.specs -Wl,--gc-sections

COMMON  = $(wildcard common/*.c)
HEADERS = $(wildcard common/*.h boot/*.h)
BOOT    = $(wildcard boot/*.c) $(COMMON)
APP     = $(wildcard app/*.c) $(COMMON)

all: build/boot.bin build/app.img build/crash.img

build:
	mkdir build

build/boot.elf: $(BOOT) $(HEADERS) boot/boot.ld | build
	$(CC) $(CFLAGS) $(BOOT) $(LDFLAGS) -T boot/boot.ld -o $@
	$(SIZE) $@

build/app.elf: $(APP) $(HEADERS) app/app.ld | build
	$(CC) $(CFLAGS) $(APP) $(LDFLAGS) -T app/app.ld -o $@
	$(SIZE) $@

build/crash.elf: $(APP) $(HEADERS) app/app.ld | build
	$(CC) $(CFLAGS) -DCRASH_AT_BOOT $(APP) $(LDFLAGS) -T app/app.ld -o $@

%.bin: %.elf
	$(OBJCOPY) -O binary $< $@

%.img: %.bin tools/pack.py
	$(PYTHON) tools/pack.py $< $@

flash: build/boot.bin
	openocd -f board/st_nucleo_f4.cfg -c "program build/boot.bin 0x08000000 verify reset exit"

test: all
	$(PYTHON) test/test_boot.py
	$(PYTHON) test/powercut.py

clean:
	$(PYTHON) -c "import shutil; shutil.rmtree('build', True)"

.PHONY: all flash test clean
.SECONDARY:
