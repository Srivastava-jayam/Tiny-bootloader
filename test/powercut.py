"""Cuts the power at every flash write and erase of an update, one at a time."""
import os
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

from board import HZ, Port
from test_boot import BUILD, new_board, pack, run_upload

OLD = (BUILD / "app.bin").read_bytes()
NEW = OLD.replace(b"app running", b"new app run")


def new_image(folder):
    path = Path(folder) / "new.img"
    path.write_bytes(pack(NEW))
    return path


def prepare():
    board = new_board()
    text = run_upload(board, BUILD / "app.img")
    assert "boot ok" in text, text
    return board


def console(board, seconds):
    port = Port(board)
    end = board.now + seconds * HZ
    text = b""
    while board.now < end and b"app" not in text and b"update mode" not in text:
        text += port.read(32)
    return text


def try_cuts(cuts):
    board = prepare()
    state = board.save()
    results = []
    with tempfile.TemporaryDirectory() as folder:
        image = new_image(folder)
        for cut in cuts:
            board.load(state)
            console(board, 10)
            board.ops, board.cut_at = 0, cut
            run_upload(board, image)
            assert not board.powered, cut

            # the second cut lands somewhere in the recovery
            board.power_on()
            board.ops, board.cut_at = 0, cut % 37 + 1
            console(board, 10)
            board.cut_at = None
            board.power_on()
            text = console(board, 10)
            if b"new app run" in text:
                results.append("new app")
            elif b"app running" in text:
                results.append("old app")
            elif b"update mode" in text and "app" in run_upload(board, "--boot"):
                results.append("update mode")
            else:
                results.append(f"cut {cut} not recovered")
    return results


def main():
    step = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    board = prepare()
    board.ops = 0
    with tempfile.TemporaryDirectory() as folder:
        assert "new app run" in run_upload(board, new_image(folder))

    workers = max(1, (os.cpu_count() or 2) - 2)
    cuts = range(1, board.ops + 1, step)
    with Pool(workers) as pool:
        results = sum(pool.map(try_cuts, [cuts[i::workers] for i in range(workers)]), [])

    print(f"{len(results)} power cuts")
    for name in sorted(set(results)):
        print(f"  {name}: {results.count(name)}")
    sys.exit(any("not recovered" in r for r in results))


if __name__ == "__main__":
    main()
