import argparse
import sys
import time

import serial

ACK = 0x06
NAK = 0x15
HEADER = 12
BLOCK = 256


def reply(port, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        c = port.read(1)
        if c and c[0] == ACK:
            return
        if c and c[0] == NAK:
            sys.exit("\nboard says: " + port.readline().decode(errors="replace").strip())
    raise TimeoutError


def connect(port):
    for attempt in range(10):
        port.reset_input_buffer()
        port.write(b"?")
        try:
            reply(port, 0.3)
        except TimeoutError:
            if attempt == 0:
                port.write(b"u")
            continue
        # a slow board may still answer the previous try
        time.sleep(0.1)
        port.reset_input_buffer()
        return
    sys.exit("no answer, hold the blue button while pressing reset and try again")


def listen(port, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        text = port.read(64).replace(bytes([ACK]), b"")
        sys.stdout.write(text.decode(errors="replace"))
        sys.stdout.flush()


def send(port, image, stop_at):
    port.write(b"w" + image[:HEADER])
    reply(port, 5)

    data = image[HEADER:]
    for off in range(0, len(data), BLOCK):
        if stop_at is not None and off >= stop_at:
            print(f"\nstopped after {off} bytes")
            break
        port.write(data[off:off + BLOCK])
        reply(port, 2)
        done = min(off + BLOCK, len(data))
        print(f"\r{done}/{len(data)} bytes", end="", flush=True)
    reply(port, 5)
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", help="COM5, /dev/ttyACM0, ...")
    ap.add_argument("image", nargs="?", help="file made by pack.py")
    ap.add_argument("--damage", type=int, metavar="N", help="flip one bit in byte N")
    ap.add_argument("--stop-at", type=int, metavar="N", help="stop sending after N bytes")
    ap.add_argument("--boot", action="store_true", help="leave update mode without an update")
    args = ap.parse_args()

    if not args.image and not args.boot:
        ap.error("need an image or --boot")

    image = b""
    if args.image:
        with open(args.image, "rb") as f:
            image = bytearray(f.read())
        if args.damage is not None:
            image[HEADER + args.damage] ^= 1

    with serial.Serial(args.port, 115200, timeout=0.1) as port:
        connect(port)
        try:
            if args.boot:
                port.write(b"b")
                reply(port, 2)
            else:
                send(port, image, args.stop_at)
        except TimeoutError:
            sys.exit("\nboard stopped answering")
        listen(port, 8)


if __name__ == "__main__":
    main()
