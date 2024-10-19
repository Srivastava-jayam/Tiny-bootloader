# tiny-bootloader

A small bootloader for the Nucleo-F446RE. It updates firmware over the USB serial port, recovers from bad updates and power cuts, and prints where the last crash happened.

## Memory map

| Area | Address | Size |
|---|---|---|
| Bootloader | `0x08000000` | 32 KB |
| Status flags | `0x08008000` | 16 KB |
| Application | `0x08020000` | 128 KB |
| Spare slot | `0x08040000` | 128 KB |

## How it works

New firmware goes into the spare slot first and is copied over the application only if its CRC is correct. If power fails during the copy, it starts again on the next boot.

The bootloader stays in update mode if the application is damaged, the blue button is held during reset, or the last three boots failed.

## Build

Needs Arm GNU Toolchain 13, make, Python 3 and OpenOCD.

```
pip install pyserial
make
make flash
```

## Upload

```
python tools/upload.py COM5 build/app.img
```

## Find a crash

Send `x` to the demo application from a serial terminal at 115200 baud. It crashes, and the bootloader prints the saved registers. Look up the `pc` value with:

```
arm-none-eabi-addr2line -f -e build/app.elf <pc>
```

## Tests

```
pip install unicorn
make test
```

Runs the bootloader and application on a simulated board.

## Author

Jayam Srivastava
