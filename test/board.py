"""Enough of an STM32F446 to run the real binaries. Time is counted in 16 MHz cycles."""
import random
import struct

from unicorn import (UC_ARCH_ARM, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_MEM_WRITE,
                     UC_MODE_MCLASS, UC_MODE_THUMB, Uc, UcError)
from unicorn import arm_const as arm

HZ = 16_000_000
MS = HZ // 1000
FLASH, STATUS, APP, SPARE = 0x08000000, 0x08008000, 0x08020000, 0x08040000
RAM, BACKUP = 0x20000000, 0x40024000
SECTORS = {2: (0x8000, 0x4000), 5: (0x20000, 0x20000), 6: (0x40000, 0x20000)}

AHB1RSTR, APB1RSTR, AHB1ENR, APB1ENR = 0x40023810, 0x40023820, 0x40023830, 0x40023840
MODER, AFRL, GPIOC_IDR = 0x40020000, 0x40020020, 0x40020810
UART_SR, UART_DR, UART_BRR, UART_CR1 = 0x40004400, 0x40004404, 0x40004408, 0x4000440C
FLASH_KEYR, FLASH_SR, FLASH_CR = 0x40023C04, 0x40023C0C, 0x40023C10
PWR_CR = 0x40007000
IWDG_KR, IWDG_PR, IWDG_RLR, IWDG_SR = 0x40003000, 0x40003004, 0x40003008, 0x4000300C
SYST_CSR, SYST_RVR, SYST_CVR = 0xE000E010, 0xE000E014, 0xE000E018
VTOR, AIRCR, CCR, CFSR, HFSR = 0xE000ED08, 0xE000ED0C, 0xE000ED14, 0xE000ED28, 0xE000ED2C

# start, end, enable register, reset register, bit
CLOCKS = [
    (0x40020000, 0x40020400, AHB1ENR, AHB1RSTR, 0),
    (0x40020800, 0x40020C00, AHB1ENR, AHB1RSTR, 2),
    (0x40024000, 0x40025000, AHB1ENR, None, 18),
    (0x40004400, 0x40004800, APB1ENR, APB1RSTR, 17),
    (0x40007000, 0x40007400, APB1ENR, APB1RSTR, 28),
]

STACKED = (arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1, arm.UC_ARM_REG_R2,
           arm.UC_ARM_REG_R3, arm.UC_ARM_REG_R12, arm.UC_ARM_REG_LR)


class Board:
    def __init__(self, bootloader):
        self.now = 0
        self.out = []           # (time, byte) seen by the PC
        self.line = []          # (time, byte) on the way to the board
        self.line_free = 0
        self.lost = 0
        self.button = False
        self.ops = 0
        self.cut_at = None
        self.powered = True
        self.resets = 0
        self.error = None
        self.traps = []
        self.backup = bytearray(0x1000)

        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.ctl_set_cpu_model(arm.UC_CPU_ARM_CORTEX_M4)
        uc.mem_map(FLASH, 0x80000)
        uc.mem_write(FLASH, b"\xff" * 0x80000)
        uc.mem_write(FLASH, bootloader)
        uc.mem_map(RAM, 0x20000)
        for page in (0x40003000, 0x40004000, 0x40007000, 0x40020000,
                     0x40023000, 0x40024000, 0xE000E000):
            uc.mmio_map(page, 0x1000, self._read, page, self._write, page)
        uc.hook_add(UC_HOOK_BLOCK, self._block)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._program, begin=FLASH, end=FLASH + 0x7FFFF)
        self.power_on()

    # power and reset

    def power_on(self, coin_cell=False):
        self.powered = True
        noise = random.Random(self.ops)
        self.uc.mem_write(RAM, noise.randbytes(0x20000))
        if not coin_cell:
            self.backup[:] = noise.randbytes(0x1000)
        self._reset()

    def save(self):
        return self.read(FLASH, 0x80000), bytes(self.backup)

    def load(self, state):
        self.uc.mem_write(FLASH, state[0])
        self.out, self.line, self.line_free, self.lost = [], [], 0, 0
        self.power_on()
        self.backup[:] = state[1]

    def read(self, addr, size):
        return bytes(self.uc.mem_read(addr, size))

    def word(self, addr):
        return struct.unpack("<I", self.read(addr, 4))[0]

    def _reset(self):
        self.out = [b for b in self.out if b[0] <= self.now]
        self.regs = {FLASH_CR: 1 << 31, MODER: 0xA8000000}
        self.keys = 0
        self.rx = None
        self.txe_at = self.tx_free = 0
        self.last_sr = None
        self.tick_from = self.now
        self.tick_seen = 0
        self.handler = False
        self.watchdog = None
        self.last_block = 0
        sp, pc = struct.unpack("<II", self.read(FLASH, 8))
        self.uc.reg_write(arm.UC_ARM_REG_MSP, sp)
        self.uc.reg_write(arm.UC_ARM_REG_SP, sp)
        self.uc.reg_write(arm.UC_ARM_REG_PRIMASK, 0)
        self.pc = pc
        self._trap_divides()

    def _trap_divides(self):
        """The CPU model does not raise divide by zero, so watch each udiv."""
        for hook in self.traps:
            self.uc.hook_del(hook)
        self.traps = []
        code = struct.unpack("<8192H", self.read(APP, 0x4000))
        for i in range(len(code) - 1):
            if code[i] & 0xFFF0 == 0xFBB0 and code[i + 1] & 0xF0F0 == 0xF0F0:
                addr = APP + 2 * i
                self.traps.append(self.uc.hook_add(
                    UC_HOOK_CODE, self._divide, code[i + 1] & 0xF, addr, addr))

    # time

    def _stop(self, reason):
        self.reason = reason
        self.uc.emu_stop()

    def _fail(self, text):
        self.error = self.error or text
        self._stop("error")

    def _block(self, uc, addr, size, _):
        self.now += size * 2 // 3 + 2
        if addr == self.last_block and size == 2:
            self.now += MS
        self.last_block = addr
        if self.watchdog and self.now > self.watchdog:
            self._stop("watchdog")
        elif self.now >= self.deadline:
            self._stop("pause")

    def _ticks(self):
        if not self.regs.get(SYST_CSR, 0) & 1:
            return 0
        return (self.now - self.tick_from) // (self.regs[SYST_RVR] + 1)

    def _settle(self):
        while self.line and self.line[0][0] <= self.now:
            byte = self.line.pop(0)[1]
            if self.regs.get(UART_CR1, 0) & 0x2004 != 0x2004:
                continue
            if self.rx is None:
                self.rx = byte
            else:
                self.lost += 1

    def _idle(self):
        """Nothing changed since the last poll, so jump to the next event."""
        events = [self.deadline]
        if self.line:
            events.append(self.line[0][0])
        events += [t for t in (self.txe_at, self.tx_free) if t > self.now]
        if self.regs.get(SYST_CSR, 0) & 1:
            period = self.regs[SYST_RVR] + 1
            events.append(self.tick_from + (self._ticks() + 1) * period)
        self.now = max(self.now, min(events))

    def _poll(self):
        if self.regs.get(SYST_CSR, 0) & 3 == 3 and not self.handler:
            if self._ticks() > self.tick_seen:
                self._stop("tick")
        if self.now >= self.deadline or (self.until and self.until()):
            self._stop("pause")

    # peripherals

    def _clocked(self, addr):
        for start, end, enable, _, bit in CLOCKS:
            if start <= addr < end and not self.regs.get(enable, 0) >> bit & 1:
                self._fail(f"{addr:#x} used without its clock")

    def _read(self, uc, offset, size, page):
        addr = page + offset
        self._clocked(addr)
        if page == BACKUP:
            return int.from_bytes(self.backup[offset:offset + size], "little")
        if addr == UART_SR:
            self._settle()
            sr = self._uart_sr()
            if sr == self.last_sr:
                self._idle()
                self._settle()
                sr = self._uart_sr()
            self.last_sr = sr
            self._poll()
            return sr
        if addr == UART_DR:
            byte, self.rx, self.last_sr = self.rx or 0, None, None
            return byte
        if addr == GPIOC_IDR:
            return 0 if self.button else 1 << 13
        if addr == SYST_CSR:
            flag = self._ticks() > self.tick_seen
            self.tick_seen = self._ticks()
            return self.regs.get(addr, 0) | flag << 16
        if addr in (IWDG_SR, FLASH_SR):
            return 0
        return self.regs.get(addr, 0)

    def _uart_sr(self):
        return ((self.rx is not None) << 5 | (self.now >= self.tx_free) << 6 |
                (self.now >= self.txe_at) << 7)

    def _write(self, uc, offset, size, value, page):
        addr = page + offset
        self._clocked(addr)
        if page == BACKUP:
            if not self.regs.get(PWR_CR, 0) & 1 << 8:
                self._fail("backup memory is write protected")
            self.backup[offset:offset + size] = value.to_bytes(size, "little")
        elif addr == UART_DR:
            self._send(value & 0xFF)
        elif addr == FLASH_KEYR:
            if value != (0x45670123, 0xCDEF89AB)[self.keys]:
                self._fail("wrong flash key")
            self.keys += 1
            if self.keys == 2:
                self.regs[FLASH_CR] &= ~(1 << 31)
                self.keys = 0
        elif addr == FLASH_CR:
            if self.regs[FLASH_CR] >> 31:
                self._fail("FLASH_CR written while locked")
            self.regs[addr] = value & ~(1 << 16)
            if value & 1 << 16:
                self._erase(value)
        elif addr == IWDG_KR:
            self._feed(value)
        elif addr == AIRCR:
            if value == 0x05FA0004:
                self._stop("reset")
        else:
            if addr == SYST_CVR or addr == SYST_CSR:
                self.tick_from, self.tick_seen = self.now, 0
            if addr in (AHB1RSTR, APB1RSTR):
                self._reset_peripherals(addr, value)
            self.regs[addr] = value

    def _reset_peripherals(self, register, value):
        for start, end, _, reset, bit in CLOCKS:
            if reset == register and value >> bit & 1:
                for addr in [a for a in self.regs if start <= a < end]:
                    del self.regs[addr]
                if start <= UART_SR < end:
                    self.rx = None
                    self.out = [b for b in self.out if b[0] <= self.now]
                    self.txe_at = self.tx_free = 0
        self.regs.setdefault(MODER, 0xA8000000)

    def _send(self, byte):
        baud = HZ / self.regs.get(UART_BRR, 1)
        if self.regs.get(UART_CR1, 0) & 0x2008 != 0x2008 or abs(baud / 115200 - 1) > 0.02:
            self._fail("UART not set up")
        if self.regs[MODER] >> 4 & 0xF != 0xA or self.regs.get(AFRL, 0) >> 8 & 0xFF != 0x77:
            self._fail("UART pins not set up")
        if self.now < self.txe_at:
            self._fail("UART byte overwritten")
        self.txe_at = max(self.now, self.tx_free)
        self.tx_free = self.txe_at + 10 * self.regs[UART_BRR]
        self.out.append((self.tx_free, byte))
        self.last_sr = None

    def _feed(self, key):
        if key == 0xCCCC or key == 0xAAAA and self.watchdog:
            steps = self.regs.get(IWDG_RLR, 0xFFF) + 1
            self.watchdog = self.now + (4 << self.regs.get(IWDG_PR, 0)) * steps * HZ // 32000

    # flash, the CPU is stalled while it is busy

    def _cut(self):
        self.ops += 1
        if self.ops != self.cut_at:
            return False
        self.cut_at = None
        self._stop("cut")
        return True

    def _erase(self, cr):
        sector = cr >> 3 & 0xF
        if not cr & 2 or cr & 1 or sector not in SECTORS:
            return self._fail(f"bad erase, FLASH_CR {cr:#x}")
        offset, size = SECTORS[sector]
        data = b"\xff" * size
        self.now += (500 if size == 0x4000 else 2000) * MS
        if self._cut():
            old = self.read(FLASH + offset, size)
            noise = random.Random(self.ops)
            how = noise.randrange(3)
            if how == 0:
                done = noise.randrange(size)
                data = data[:done] + old[done:]
            elif how == 1:
                data = bytes(a | b for a, b in zip(old, noise.randbytes(size)))
            else:
                data = old
        self.uc.mem_write(FLASH + offset, data)

    def _program(self, uc, access, addr, size, value, _):
        value &= 0xFFFFFFFF
        cr = self.regs[FLASH_CR]
        if addr < STATUS or size != 4 or addr % 4 or cr >> 31 or cr & 0x303 != 0x201:
            return self._fail(f"bad flash write at {addr:#x}")
        if self.word(addr) != 0xFFFFFFFF:
            return self._fail(f"{addr:#x} written twice")
        self.now += HZ * 16 // 1_000_000
        if self._cut():
            noise = random.Random(self.ops)
            if noise.random() < 0.7:
                value |= noise.getrandbits(32)
            self.torn = addr, value

    # exceptions

    def _divide(self, uc, addr, size, divisor):
        if uc.reg_read(arm.UC_ARM_REG_R0 + divisor) == 0 and self.regs.get(CCR, 0) & 1 << 4:
            self.fault_pc = addr
            self._stop("divide")

    def _enter(self, number, pc):
        uc = self.uc
        sp = uc.reg_read(arm.UC_ARM_REG_SP)
        pad = sp % 8
        sp -= 32 + pad
        frame = [uc.reg_read(r) for r in STACKED]
        psr = uc.reg_read(arm.UC_ARM_REG_XPSR) & ~0x200 | 1 << 24 | (pad and 0x200)
        uc.mem_write(sp, struct.pack("<8I", *frame, pc & ~1, psr))
        uc.reg_write(arm.UC_ARM_REG_SP, sp)
        uc.reg_write(arm.UC_ARM_REG_LR, 0xFFFFFFF9)
        self.pc = self.word(self.regs.get(VTOR, FLASH) + 4 * number)
        self.handler = True

    def _leave(self):
        uc = self.uc
        sp = uc.reg_read(arm.UC_ARM_REG_SP)
        frame = struct.unpack("<8I", self.read(sp, 32))
        for register, value in zip(STACKED, frame):
            uc.reg_write(register, value)
        uc.reg_write(arm.UC_ARM_REG_SP, sp + 32 + (4 if frame[7] & 0x200 else 0))
        uc.reg_write(arm.UC_ARM_REG_XPSR, frame[7] & ~0x200)
        self.pc = frame[6]
        self.handler = False

    def run(self, cycles, until=None):
        self.deadline = self.now + cycles
        self.until = until
        while self.now < self.deadline and not (until and until()):
            if not self.powered:
                self.now = self.deadline
                self.line.clear()
                return
            self.reason = self.torn = self.last_sr = None
            fault = None
            try:
                self.uc.emu_start(self.pc | 1, 0xFFFFFFFE)
            except UcError as e:
                fault = e
            pc = self.uc.reg_read(arm.UC_ARM_REG_PC)
            if self.error:
                raise AssertionError(f"{self.error} (pc {pc:#x})")

            if self.reason == "cut":
                if self.torn:
                    self.uc.mem_write(self.torn[0], struct.pack("<I", self.torn[1]))
                self.out = [b for b in self.out if b[0] <= self.now]
                self.powered = False
            elif self.reason in ("reset", "watchdog"):
                self.resets += 1
                self._reset()
            elif self.reason == "divide":
                self.regs[CFSR], self.regs[HFSR] = 1 << 25, 1 << 30
                self._enter(3, self.fault_pc)
            elif pc >= 0xFFFFFF00:
                self._leave()
            elif fault:
                raise AssertionError(f"{fault} at {pc:#x}")
            elif self.reason == "tick":
                self.tick_seen = self._ticks()
                self._enter(15, pc)
            else:
                self.pc = pc


class Port:
    """Stands in for serial.Serial, with 1 ms of USB delay each way."""

    def __init__(self, board, timeout=0.1):
        self.board = board
        self.timeout = timeout

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def _ready(self):
        return sum(t + MS <= self.board.now for t, _ in self.board.out)

    def read(self, size=1):
        self.board.run(int(self.timeout * HZ), lambda: self._ready() >= size)
        count = min(size, self._ready())
        data = bytes(b for _, b in self.board.out[:count])
        del self.board.out[:count]
        return data

    def readline(self):
        line = b""
        while not line.endswith(b"\n"):
            byte = self.read()
            if not byte:
                break
            line += byte
        return line

    def write(self, data):
        board = self.board
        t = max(board.now + MS, board.line_free)
        for byte in data:
            t += 1390
            board.line.append((t, byte))
        board.line_free = t

    def reset_input_buffer(self):
        del self.board.out[:self._ready()]


class Clock:
    """Stands in for the time module."""

    def __init__(self, board):
        self.board = board

    def monotonic(self):
        return self.board.now / HZ

    def sleep(self, seconds):
        self.board.run(int(seconds * HZ))
