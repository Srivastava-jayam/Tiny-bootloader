import contextlib
import io
import re
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import zlib
from pathlib import Path

from board import APP, FLASH, HZ, SPARE, STATUS, Board, Clock, Port

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"

sys.modules["serial"] = types.ModuleType("serial")
sys.path.insert(0, str(ROOT / "tools"))
import upload

EV_OK = 0xA5A50002


def pack(data, crc=None):
    crc = zlib.crc32(data) if crc is None else crc
    return struct.pack("<III", 0x31544254, len(data), crc) + data


def run_upload(board, *args):
    """Runs tools/upload.py against the board and returns what it printed."""
    upload.serial.Serial = lambda name, baud, timeout: Port(board, timeout)
    upload.time = Clock(board)
    sys.argv = ["upload.py", "COM1", *map(str, args)]
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        try:
            upload.main()
        except SystemExit as e:
            text.write(str(e))
    return re.sub(r"\r\d+/\d+ bytes", "", text.getvalue())


def new_board():
    return Board((BUILD / "boot.bin").read_bytes())


class BootTest(unittest.TestCase):
    def setUp(self):
        self.board = new_board()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def image(self, data):
        path = Path(self.dir.name) / "test.img"
        path.write_bytes(data)
        return path

    def console(self, seconds):
        port = Port(self.board)
        end = self.board.now + seconds * HZ
        text = b""
        while self.board.now < end:
            text += port.read(64)
        return text.decode(errors="replace")

    def install(self, name="app.img"):
        text = run_upload(self.board, BUILD / name)
        self.assertIn("copying", text)
        self.assertEqual(self.board.lost, 0)
        return text

    def test_empty_board_waits_for_an_update(self):
        text = self.console(2)
        self.assertIn("update mode", text)
        self.assertNotIn("last crash", text)

    def test_first_install(self):
        self.assertIn("boot ok", self.install())

    def test_update_from_running_app(self):
        self.install()
        self.assertIn("boot ok", self.install())

    def test_damaged_image(self):
        self.install()
        text = run_upload(self.board, BUILD / "app.img", "--damage", 100)
        self.assertIn("image check failed", text)
        self.assertIn("boot ok", run_upload(self.board, "--boot"))

    def test_incomplete_image(self):
        self.install()
        text = run_upload(self.board, BUILD / "app.img", "--stop-at", 512)
        self.assertIn("board says: timeout", text)
        self.assertIn("boot ok", run_upload(self.board, "--boot"))

    def test_not_an_image(self):
        text = run_upload(self.board, self.image(b"hello world, this is no image"))
        self.assertIn("not an image", text)

    def test_wrong_link_address(self):
        text = run_upload(self.board, self.image(pack((BUILD / "boot.bin").read_bytes())))
        self.assertIn("image check failed", text)

    def test_largest_image(self):
        app = (BUILD / "app.bin").read_bytes()
        data = app + bytes(i * 7 & 0xFF for i in range(128 * 1024 - 16 - len(app)))
        for _ in range(2):
            text = run_upload(self.board, self.image(pack(data)))
            self.assertIn("app running", text)
            self.assertEqual(self.board.lost, 0)
        self.assertEqual(self.board.read(APP, len(data)), data)

        text = run_upload(self.board, self.image(pack(data + bytes(4))))
        self.assertIn("bad size", text)

    def test_crash_is_traced_to_its_line(self):
        self.install()
        Port(self.board).write(b"x")
        text = self.console(5)
        self.assertIn("boot ok", text)
        self.assertIn("cfsr 0x02000000", text)

        pc = re.search(r"last crash: pc (0x\w+)", text)[1]
        where = subprocess.run(
            ["arm-none-eabi-addr2line", "-e", str(BUILD / "app.elf"), pc],
            capture_output=True, text=True, check=True).stdout
        line = int(re.search(r"main\.c:(\d+)", where)[1])
        source = (ROOT / "app" / "main.c").read_text().splitlines()
        self.assertIn("sum / count", source[line - 1])

    def test_crash_log_without_power(self):
        self.install()
        Port(self.board).write(b"x")
        self.console(5)
        self.board.power_on(coin_cell=True)
        self.assertIn("last crash", self.console(1))
        self.board.power_on()
        self.assertNotIn("last crash", self.console(1))

    def test_three_failed_boots(self):
        text = self.install("crash.img")
        self.assertEqual(text.count("app running"), 3)
        self.assertIn("too many failed boots", text)
        self.assertIn("boot ok", self.install())

    def test_frozen_app(self):
        code = struct.pack("<II", 0x20020000, APP + 9) + b"\xfe\xe7\x00\xbf"
        run_upload(self.board, self.image(pack(code)))
        self.assertIn("too many failed boots", self.console(20))
        self.assertIn("boot ok", self.install())

    def test_button(self):
        self.install()
        self.board.button = True
        self.board.power_on()
        self.assertIn("update mode", self.console(1))

    def test_broken_app_is_restored_from_spare(self):
        self.install()
        self.board.uc.mem_write(APP + 64, bytes(4))
        self.board.power_on()
        text = self.console(6)
        self.assertIn("copying", text)
        self.assertIn("boot ok", text)

    def test_upload_while_board_is_starting(self):
        """Checking two full slots takes longer than the script waits for a reply."""
        size = 128 * 1024 - 16
        broken = bytes(size) + struct.pack("<4I", size, 1, 0, 0x31544254)
        self.board.uc.mem_write(APP, broken)
        self.board.uc.mem_write(SPARE, broken)
        state = self.board.save()

        self.board.power_on()
        start = self.board.now
        port = Port(self.board, 0.001)
        text = b""
        while b"update mode" not in text:
            text += port.read(64)
        ready = (self.board.now - start) / HZ

        for step in range(-12, 4):
            self.board.load(state)
            self.board.run(int((ready - 0.3 + step / 2000) * HZ))
            with self.subTest(step=step):
                self.assertIn("boot ok", run_upload(self.board, BUILD / "app.img"))
    def test_full_status_area(self):
        self.install()
        self.board.uc.mem_write(STATUS, struct.pack("<I", EV_OK) * 4096)
        self.board.power_on()
        self.assertIn("boot ok", self.console(6))
        self.assertEqual(self.board.word(STATUS + 8), 0xFFFFFFFF)

    def test_bootloader_is_never_changed(self):
        before = self.board.read(FLASH, 0x8000)
        self.install()
        self.install("crash.img")
        self.assertEqual(self.board.read(FLASH, 0x8000), before)


if __name__ == "__main__":
    unittest.main()
