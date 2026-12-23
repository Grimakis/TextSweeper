#!/usr/bin/env python3
"""Exercise a packed TextSweeper artifact with the Model 100 ROM fixture runner."""

import argparse
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path

WIDTH, HEIGHT = 32, 8
PANE = 8
CELLS = WIDTH * HEIGHT
START = (16, 3)
FLAG, HIDDEN = 255, 239


def neighbors(x, y):
    return {
        (column, row)
        for row in range(max(0, y - 1), min(HEIGHT, y + 2))
        for column in range(max(0, x - 1), min(WIDTH, x + 2))
    }


def move(start, end):
    x, y = end[0] - start[0], end[1] - start[1]
    return ("d" * x if x >= 0 else "a" * -x) + ("s" * y if y >= 0 else "w" * -y)


def visit(start, tiles, key):
    keys = []
    for tile in tiles:
        keys.append(move(start, tile) + key)
        start = tile
    return "".join(keys), start


@dataclass(frozen=True)
class Snapshot:
    clock_reads: int
    cycles: int
    screen: bytes
    board: tuple[int, ...]
    board_bytes: int
    board_array_bytes: int
    resident_basic_bytes: int

    def char(self, x, y):
        return self.screen[y * 40 + PANE + x]

    def field(self, x, y, field):
        return self.board[field * CELLS + y * WIDTH + x]

    @property
    def remaining(self):
        return int(self.screen[5 * 40 : 5 * 40 + PANE])

    @property
    def mines(self):
        return {
            (x, y)
            for y in range(HEIGHT)
            for x in range(WIDTH)
            if self.field(x, y, 0) & 1
        }

    @property
    def bottom_row(self):
        return self.screen[7 * 40 + PANE : 8 * 40]


def parse_snapshots(output):
    lines = output.splitlines()
    snapshots = []
    for timing, screen, board in zip(lines[::3], lines[1::3], lines[2::3], strict=True):
        clock_reads, cycles, board_array_bytes, resident_basic_bytes = map(int, timing.split())
        payload = bytes.fromhex(board)
        if len(payload) == CELLS:
            counts = tuple(tile & 15 for tile in payload)
            status = tuple(int(bool(tile & 16)) + (2 if tile & 192 else 0)
                           for tile in payload)
            display = tuple(((48 + count if count else 32) if tile & 128
                             else 1 if tile & 32 else 0)
                            for tile, count in zip(payload, counts, strict=True))
            state = status + display + counts
        else:
            state = struct.unpack("<768h", payload) if payload else ()
        snapshots.append(Snapshot(clock_reads, cycles, bytes.fromhex(screen), state,
                                  len(payload), board_array_bytes, resident_basic_bytes))
    return snapshots


def flag_fixtures(run):
    for keys, tile in (("wfs ", (16, 2)), ("afd ", (15, 3))):
        revealed, unflagged, repeated = run(0, " 1" + keys, move(START, tile) + "f ", " ")
        assert revealed.char(*tile) == FLAG, f"flag disappeared at {tile}"
        assert revealed.field(*tile, 0) == 0, f"flagged tile was revealed at {tile}"
        assert revealed.field(*tile, 1) == 1, f"flag state changed at {tile}"
        assert revealed.remaining == 226 - sum(state == 2 for state in revealed.board[:CELLS])
        assert unflagged.remaining == revealed.remaining - 1
        assert repeated.remaining == unflagged.remaining
        assert revealed.screen[3 * 40 : 3 * 40 + PANE] == b" SQUARES"


def setup_message_fixture(run):
    tile = (9, 3)
    before, revealed = run(0, " 5217\r" + move(START, tile) + "f", move(tile, START) + " ")
    assert before.char(*tile) == FLAG
    assert revealed.field(*tile, 0) < 2 and revealed.field(*tile, 1) == 1
    assert revealed.char(*tile) == FLAG, "setup messages erased a flag outside the flood"


def display_fixtures(run):
    bottom_right = (31, 7)
    ready, help_screen, restored, original, redrawn, after_help, unflagged = run(
        0, " 1", "H", "h", " " + move(START, bottom_right) + "f", "%", "hh", "f"
    )
    assert ready.screen[:8] == b"    TEXT" and ready.screen[-40:-32] == b"  [H]elp"
    assert all(ready.char(x, y) == HIDDEN for x in range(WIDTH) for y in range(HEIGHT))
    assert help_screen.screen[:40] == b"               Controls                 "
    assert b"Help Menu / Return:" in help_screen.screen and help_screen.screen[-1] == 238
    assert restored.screen == ready.screen and restored.board == ready.board
    assert restored.clock_reads == 0
    assert original.char(*bottom_right) == FLAG and unflagged.char(*bottom_right) == HIDDEN
    assert original.screen[:8] == b"    TEXT", "last cell scrolled the screen"
    assert original.board == redrawn.board == after_help.board
    row = original.bottom_row
    assert all(character in row for character in (32, HIDDEN, FLAG))
    assert any(49 <= character <= 56 for character in row)
    assert redrawn.screen == original.screen, "bottom row changed on redraw"
    assert after_help.screen == redrawn.screen, "Help did not restore the screen"


def quit_fixture(run):
    opened, quit_prompt, cancelled = run(0, " 1 ", "!xy", "r")
    for label in (b"[R]esume", b"[T]itle", b"[M]enu"):
        assert label in quit_prompt.screen
    assert cancelled.board == opened.board
    assert cancelled.screen == opened.screen, "cancelling quit changed the screen"
    ready, help_screen, cancelled, restored, flagged = run(0, " 1", "h", "!R", "H", "!rf")
    assert help_screen.screen == cancelled.screen and ready.screen == restored.screen
    assert flagged.char(*START) == FLAG, "flag misplaced after cancelling quit"

    title, ready, resumed = run(0, " 1 !t", " 2", "!r")
    assert b"TEXT SWEEPER" in title.screen
    assert ready.remaining == 210 and resumed.screen == ready.screen


def verify_board(snapshot, start, mine_count, *, clock_reads=1):
    mines = snapshot.mines
    assert len(mines) == mine_count, f"expected {mine_count} unique mines, got {len(mines)}"
    assert not mines & neighbors(*start), f"mine in the first-click exclusion at {start}"
    for y in range(HEIGHT):
        for x in range(WIDTH):
            count = len(mines & neighbors(x, y))
            assert snapshot.field(x, y, 2) == count, f"wrong adjacency at {(x, y)}"
    assert snapshot.clock_reads == clock_reads, f"read the clock {snapshot.clock_reads} times"


def setup_fixtures(run):
    for preset, count in enumerate((30, 46, 52, 36), start=1):
        for start in ((0, 0), (16, 0), START):
            snapshot, = run(0, f" {preset}" + move(START, start) + " ")
            verify_board(snapshot, start, count)
    for invalid, count in ((9, 10), (218, 217)):
        snapshot, = run(0, f" 5{invalid}\r{count}\r" + move(START, (31, 7)) + " ")
        verify_board(snapshot, (31, 7), count)

    clock_values = (0, 1, 3599, 3600, 45296, 86399)
    boards = []
    for seconds in clock_values:
        ready, snapshot = run(seconds, " 1", " ")
        verify_board(snapshot, START, 30)
        boards.append(snapshot.mines)
        print(f"  clock {seconds:05d}, first reveal {snapshot.cycles - ready.cycles} cycles")
    midnight, = run(0, " 1 ")
    last_second, = run(86399, " 1 ")
    assert boards[0] == midnight.mines and boards[-1] == last_second.mines
    assert boards[0] != boards[3], "changing only the hour produced the same board"


def chord_and_replay_fixtures(run):
    opened, = run(0, " 1 ")
    mines = opened.mines
    numbered = [
        (x, y)
        for y in range(HEIGHT)
        for x in range(WIDTH)
        if 49 <= opened.char(x, y) <= 56
    ]
    for center in numbered:
        nearby = neighbors(*center)
        safe = sorted(tile for tile in nearby - mines if opened.char(*tile) == HIDDEN)
        if safe:
            break
    else:
        raise AssertionError("fixture needs a numbered tile with hidden safe neighbors")

    mine_flags = sorted(nearby & mines)
    too_few, = run(0, " 1 " + move(START, center) + " ")
    assert too_few.remaining == opened.remaining
    assert too_few.board == opened.board

    correct_keys, position = visit(START, mine_flags, "f")
    chorded, = run(0, " 1 " + correct_keys + move(position, center) + " ")
    assert chorded.remaining < opened.remaining
    assert all(chorded.field(*tile, 0) == 2 for tile in safe)
    assert all(chorded.char(*tile) == FLAG for tile in mine_flags)

    wrong_keys, position = visit(START, mine_flags[:-1] + safe[:1], "f")
    loss, title, replayed = run(0, " 1 " + wrong_keys + move(position, center) + " ", "y", " 1 ")
    assert b"LOSE!" in loss.screen and b"TEXT SWEEPER" in title.screen
    assert loss.char(*mine_flags[-1]) == ord("*")
    assert replayed.clock_reads == 2 and replayed.board == opened.board

    custom, = run(0, " 5217\r ")
    hidden = [
        (x, y)
        for y in range(HEIGHT)
        for x in range(WIDTH)
        if custom.field(x, y, 0) == 0
    ]
    winning_keys, _ = visit(START, hidden, " ")
    victory, title = run(0, " 5217\r " + winning_keys, "y")
    assert b"WIN!" in victory.screen and b"TEXT SWEEPER" in title.screen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("rom", type=Path)
    parser.add_argument("artifacts", type=Path, nargs="+")
    fixtures = {
        "flags": flag_fixtures,
        "messages": setup_message_fixture,
        "display": display_fixtures,
        "setup": setup_fixtures,
        "chord": chord_and_replay_fixtures,
        "quit": quit_fixture,
    }
    parser.add_argument("--fixtures", nargs="+", choices=fixtures)
    args = parser.parse_args()
    failures = []
    for artifact in args.artifacts:
        def run(seconds, *actions):
            result = subprocess.run(
                [str(args.runner.resolve()), str(args.rom), str(artifact), str(seconds), *actions],
                check=True,
                capture_output=True,
                text=True,
            )
            return parse_snapshots(result.stdout)

        for name in args.fixtures or fixtures:
            try:
                fixtures[name](run)
            except AssertionError as error:
                failures.append(f"{artifact}: {name} failed: {error}")
            except subprocess.CalledProcessError as error:
                failures.append(f"{artifact}: {name} failed:\n{error.stderr.rstrip()}")
            else:
                print(f"{artifact}: {name} passed")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    main()
