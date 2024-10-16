import struct
import sys
import zlib

MAGIC = 0x31544254

src, dst = sys.argv[1:3]
with open(src, "rb") as f:
    data = f.read()

data += b"\xff" * (-len(data) % 4)
with open(dst, "wb") as f:
    f.write(struct.pack("<III", MAGIC, len(data), zlib.crc32(data)) + data)

print(f"{dst}: {len(data)} bytes, crc {zlib.crc32(data):08x}")
