#!/usr/bin/env python3
"""Unit tests for the TextSweeper BASIC algorithms and shipped 8085 routines."""

import argparse
import re
import struct
from tempfile import TemporaryDirectory
import tomllib
import unittest
from pathlib import Path

from algorithm_harness import SOURCE, AlgorithmHarness, sixbit
from check_model100 import CELLS, FLAG, HEIGHT, WIDTH, move, neighbors, parse_snapshots

TILES = tuple((x, y) for y in range(HEIGHT) for x in range(WIDTH))
CODE = 0xa000
BUFFER = 0xb100
RESULT = 0xb400
ALTLCD = 0xfcc0
LCD = 0xfe00
LCD_BYTES = 320


def count_neighbors(mines):
    return tuple(len(mines & neighbors(x, y)) for x, y in TILES)


def left_pane():
    return 52450 in HARNESS.lines


def display_program(model, rows, stride):
    """Substitute the ROM display bytes while retaining production detection."""
    lines = dict(HARNESS.lines)
    if 31500 not in lines:
        lines[100] = f"YO%={stride}:LD%=1:ZZ%=0"
        del lines[115]
        return lines
    base = 61192 if model == 171 else 63035
    values = {1: model, 63035: 8, 63036: 40, 61192: 16, 61193: 40}
    values.update({base: rows, base+1: stride})
    for number in (100, 105, 115):
        for address, value in values.items():
            lines[number] = lines[number].replace(f"PEEK({address})", str(value))
    # The LCD projection has no DVI controller. Keep the game's stride update.
    lines[115] = lines[115].replace("WIDTH 40", "YO%=40")
    lines[15100] = lines[15100].replace("WIDTH 80:", "")
    lines[95] += ":ZZ%=0"
    return lines


def project_board(lines):
    # Project the top-left 40x8 onto the Model 100 LCD. Route offscreen
    # writes to its final cell, which closing Help will reconstruct.
    lines[16085] = "IF Y%<8 THEN " + lines[16085].replace("STRING$(BW%,239)", "STRING$(32,239)")
    program = "".join(f"{n} {line}\n" for n, line in lines.items())
    program = re.sub(r"PRINT\s*@\s*([^,]+),", r"ZZ%=\1:GOSUB 58000:PRINT@ZZ%,", program)
    program += "58000 IF ZZ%<0 OR ZZ%>=BH%*YO% THEN ERROR 5\n"
    program += "58010 IF ZZ%>=8*YO% OR ZZ% MOD YO%>=40 THEN ZZ%=319:RETURN\n"
    program += "58020 ZZ%=(ZZ%\\YO%)*40+(ZZ% MOD YO%):RETURN\n"
    return program


def uses_bitmap():
    return HARNESS.wide_ids or "NB%(6)" in HARNESS.lines.get(52410, "")


def loader_sections():
    if 56510 in HARNESS.lines:
        return [(50000, 52510), (56200, 56510)]
    return [(50000, 52510 if 52510 in HARNESS.lines else 52010)]


def adjacency_loader():
    if 52510 in HARNESS.lines:
        return [*loader_sections(), (55000, 55100)], ("GOSUB 50000", "GOSUB 55000")
    if 55110 in HARNESS.lines:
        return [(55000, 55110)], ("GOSUB 55000",)
    if 55000 in HARNESS.lines:
        return [(55000, 55020)], ("GOSUB 55000",)
    return loader_sections(), ("GOSUB 50000",)


def board_shape():
    return "127" if HARNESS.packed_board else "31,7,2"


def board_dim(count):
    suffix = "" if HARNESS.floyd else f",MI%({mine_shape(count)})"
    return f"DIM S%({board_shape()}){suffix}"


def mine_shape(count):
    return str((count - 1) // 2) if HARNESS.packed_board else f"{count - 1},1"


def mine_setup(index, x, y):
    if HARNESS.packed_board:
        return f"POKE VARPTR(MI%(0))+{index},{y * WIDTH + x}"
    return f"MI%({index},0)={x}:MI%({index},1)={y}"


def cursor_setup(x, y):
    suffix = "%" if HARNESS.packed_board else ""
    return f"X{suffix}={x}:Y{suffix}={y}"


def packed_tile_address(x, y):
    return f"VARPTR(S%(0))+{y * WIDTH + x}"


def board_setup(mines, *, start, flags=(), revealed=()):
    counts = count_neighbors(mines)
    x, y = start
    setup = [
        "GOSUB 50000:AL%=-832:YO%=40",
        board_dim(len(mines)) + ",ME$(1)",
        f'MN%={len(mines)}:MC%={CELLS-len(mines)-len(revealed)}:ME$(1)="   LOSE!"',
        cursor_setup(x, y),
        # First-click setup creates these before reveal caches XY% addresses.
        "N=0:TX%=0:TY%=0",
    ]
    if HARNESS.packed_board:
        setup.insert(1, "GOSUB 15110")
        if not HARNESS.floyd:
            for index, (x, y) in enumerate(sorted(mines)):
                setup.append(mine_setup(index, x, y))
        mine_set, flag_set, revealed_set = map(set, (mines, flags, revealed))
        for (x, y), count in zip(TILES, counts, strict=True):
            tile = (x, y)
            value = count + 16 * (tile in mine_set) + 32 * (tile in flag_set) + 128 * (tile in revealed_set)
            if value:
                setup.append(f"POKE {packed_tile_address(x, y)},{value}")
        return setup

    for index, (x, y) in enumerate(sorted(mines)):
        setup.append(f"S%({x},{y},0)=1:MI%({index},0)={x}:MI%({index},1)={y}")
    for (x, y), count in zip(TILES, counts, strict=True):
        if count:
            setup.append(f"S%({x},{y},2)={count}")
    for x, y in flags:
        setup.append(f"S%({x},{y},1)=1")
    for x, y in revealed:
        count = counts[y * WIDTH + x]
        setup.append(f"S%({x},{y},0)=2:S%({x},{y},1)={48 + count if count else 32}")
    return setup


def flood_oracle(mines, flags, revealed, start):
    """Find the safe cells reachable through blank tiles, with numbered borders."""
    counts = count_neighbors(mines)
    flags = set(flags)
    opened = set(revealed)
    frontier = set(start) - flags - opened
    while frontier:
        x, y = frontier.pop()
        if (x, y) in opened:
            continue
        opened.add((x, y))
        if not counts[y * WIDTH + x]:
            frontier.update(neighbors(x, y) - opened - flags)
    return opened


class BasicAlgorithmTests(unittest.TestCase):
    def test_declarative_fixtures(self):
        fixtures = tomllib.loads(Path(__file__).with_name("algorithm_fixtures.toml").read_text())
        for fixture in fixtures["basic"]:
            with self.subTest(name=fixture["name"]):
                sections = fixture["sections"]
                setup = fixture.get("packed_setup", fixture.get("setup", [])) if HARNESS.packed_board else fixture.get("setup", [])
                if HARNESS.packed_board and fixture.get("packed_setup"):
                    sections = [*sections, (15110, 15120)]
                if left_pane() and fixture["entry"] == 18000:
                    sections = [*sections, *loader_sections(), (55100, 55100)]
                    setup = ["GOSUB 50000:TY%=7", *setup]
                if "adjacency" in fixture and HARNESS.floyd:
                    # A one-element draw range forces rank 0, with the last corner protected.
                    fixture = dict(fixture, entry=4040, return_after=4065)
                    sections = [(4040, 4065), (15110, 15120), (55100, 55100), *loader_sections()]
                    setup = ["GOSUB 50000:GOSUB 15110:DIM S%(127):J%=1:MN%=1",
                             "TS%(2)=222:TS%(3)=2:TS%(4)=2"]
                elif "adjacency" in fixture:
                    loader, initialize = adjacency_loader()
                    sections = [*sections, *loader]
                    setup = [*setup, *initialize]
                snapshot = HARNESS.basic(
                    sections, fixture["entry"], setup=setup,
                    checks=fixture.get("checks", ()), return_after=fixture.get("return_after"),
                    clock=fixture.get("clock", 0),
                )
                if "adjacency" in fixture:
                    adjacency = fixture["adjacency"]
                    expected = [adjacency["default"]] * CELLS
                    for x, y, count in adjacency["cells"]:
                        expected[y * WIDTH + x] = count
                    self.assertEqual(snapshot.board[2 * CELLS :], tuple(expected))
                if "clock_reads" in fixture:
                    self.assertEqual(snapshot.clock_reads, fixture["clock_reads"])
                screen = "left_screen" if left_pane() and "left_screen" in fixture else "screen"
                for expected in fixture.get(screen, ()):
                    offset = expected["row"] * 40 + expected["column"]
                    data = (expected["text"].encode("ascii") if "text" in expected
                            else bytes(expected["bytes"]))
                    self.assertEqual(snapshot.screen[offset : offset + len(data)], data)

    def test_size_menu_by_display(self):
        if 31500 not in HARNESS.lines:
            self.skipTest("Requires minefield selection")
        labels = [f"{n}. {width} x {height}".encode()
                  for n, (width, height) in enumerate(
                      ((32, 8), (32, 16), (32, 24), (64, 8), (64, 16), (64, 24)), 1)]
        for model, rows, stride, options in (
            (51, 8, 40, 0), (167, 8, 40, 0), (171, 16, 40, 2),
            (51, 25, 40, 6), (171, 25, 40, 6), (51, 25, 80, 6), (171, 25, 80, 6),
        ):
            with self.subTest(model=model, rows=rows, stride=stride), TemporaryDirectory() as folder:
                listing = Path(folder) / "menu.DO"
                listing.write_text(project_board(display_program(model, rows, stride)))
                keys = [" "]
                if options:
                    keys.extend(["0x" + str(options+1), str(options)])
                result = HARNESS.run(HARNESS.rom, listing, "0", *keys)
                snapshots = parse_snapshots(result.stdout.decode())
                self.assertIn(b"Select Difficulty", snapshots[-1].screen)
                if options:
                    menu = snapshots[0].screen
                    self.assertIn(b"Select Minefield Size", menu)
                    self.assertEqual(menu, snapshots[1].screen)
                    self.assertEqual([label for label in labels if label in menu], labels[:options])

    def test_replay_can_resize(self):
        if 31500 not in HARNESS.lines:
            self.skipTest("Requires minefield selection")
        with TemporaryDirectory() as folder:
            listing = Path(folder) / "replay.DO"
            listing.write_text(project_board(display_program(171, 25, 80)))
            keys = " 65217\r "
            result = HARNESS.run("--arrays", HARNESS.rom, listing, "0", keys)
            board = bytes.fromhex(result.stdout.decode().splitlines()[2])
            self.assertEqual(len(board), 1536)
            target = next(i for i, tile in enumerate(board) if tile & 16)
            hit = move((32, 11), (target % 64, target // 64)) + " "
            result = HARNESS.run(HARNESS.rom, listing, "0", keys + hit, "y ", "11")
            lost, menu, ready = parse_snapshots(result.stdout.decode())
            self.assertIn(b"LOSE!", lost.screen)
            self.assertIn(b"Select Minefield Size", menu.screen)
            self.assertEqual(ready.board_bytes, 256)
            self.assertEqual(ready.remaining, 226)
            self.assertEqual(ready.board, (0,) * (3 * CELLS))

    def test_help_on_extended_displays(self):
        if not left_pane():
            self.skipTest("Requires the shared Help overlay")
        # Project PRINT @ positions onto the Model 100 LCD, rejecting positions
        # outside the upper-left 40x8. This exercises the BASIC layout only.
        reference = None
        for stride in (40, 80):
            lines = display_program(51, 25, stride)
            program = "".join(f"{number} {text}\n" for number, text in lines.items())
            program = re.sub(r"PRINT\s*@\s*([^,]+),", r"ZZ%=\1:GOSUB 58000:PRINT@ZZ%,", program)
            program += "58000 IF ZZ%<0 OR ZZ%>=8*YO% OR ZZ% MOD YO%>=40 THEN ERROR 5\n"
            program += "58010 ZZ%=(ZZ%\\YO%)*40+(ZZ% MOD YO%):RETURN\n"
            with TemporaryDirectory() as folder:
                listing = Path(folder) / "display.DO"
                listing.write_text(program)
                result = HARNESS.run(HARNESS.rom, listing, "0", " 11 " if 31500 in lines else " 1 ", "H", "h")
            opened, help_screen, restored = parse_snapshots(result.stdout.decode())
            self.assertIn(b"Help Menu / Return:", help_screen.screen)
            self.assertEqual(opened.screen, restored.screen)
            self.assertEqual(opened.board, restored.board)
            screens = (opened.screen, help_screen.screen)
            if reference is not None:
                self.assertEqual(screens, reference)
            reference = screens

    def test_adjacency_at_edges_and_in_dense_block(self):
        mines = {(31, 0), (0, 7), (1, 7)} | {
            (x, y) for y in range(2, 5) for x in range(15, 18)
        }
        if HARNESS.floyd:
            counts, _ = HARNESS.adjacency(mines)
            self.assertEqual(counts, count_neighbors(mines))
            self.assertEqual(counts[3 * WIDTH + 16], 9)
            return
        loader, initialize = adjacency_loader()
        setup = [f"DIM S%({board_shape()}),MI%({mine_shape(len(mines))}):MN%={len(mines)}", *initialize]
        setup += [
            mine_setup(index, x, y)
            for index, (x, y) in enumerate(sorted(mines))
        ]
        snapshot = HARNESS.basic(
            [(4600, 4660), *loader], 4600, setup=setup, return_after=4660
        )
        self.assertEqual(snapshot.board[2 * CELLS :], count_neighbors(mines))
        self.assertEqual(snapshot.field(16, 3, 2), 9)
        self.assertEqual(snapshot.board[:2 * CELLS], (0,) * (2 * CELLS))

    def test_mine_generation_excludes_start_and_is_repeatable(self):
        end = 4200 if HARNESS.floyd else 4220 if HARNESS.packed_board else 4200
        sections = [(4010, end), *loader_sections()]
        if HARNESS.packed_board:
            sections.append((15110, 15120))
        if 55100 in HARNESS.lines:
            sections.append((55100, 55110 if 55110 in HARNESS.lines else 55100))
        for x, y, mines, clock in ((0, 0, 10, 0), (31, 3, 52, 3600), (16, 3, 217, 86399)):
            with self.subTest(start=(x, y), mines=mines, clock=clock):
                setup = [
                    "GOSUB 50000",
                    f"{board_dim(mines)}:{cursor_setup(x, y)}:MN%={mines}",
                ]
                if HARNESS.packed_board:
                    setup.insert(1, "GOSUB 15110")
                bound = CELLS - len(neighbors(x, y)) if HARNESS.floyd else mines + len(neighbors(x, y))
                first, repeated = (
                    HARNESS.basic(
                        sections, 4010, setup=setup, clock=clock,
                        checks=(f"J%={bound}", "M=1"),
                        return_after=end,
                    )
                    for _ in range(2)
                )
                self.assertEqual(first.clock_reads, 1)
                self.assertEqual(first.board, repeated.board)
                self.assertEqual(len(first.mines), mines)
                self.assertFalse(first.mines & neighbors(x, y))
                counts = count_neighbors(first.mines) if HARNESS.floyd else (0,) * CELLS
                self.assertEqual(first.board[CELLS:], (0,) * CELLS + counts)

    def run_reveal(self, mines, start, *, flags=(), revealed=(), checks=()):
        if uses_bitmap():
            empty = "(NB%(5) OR NB%(6))=0" if HARNESS.wide_ids else "(NB%(4) OR NB%(5))=0"
            if HARNESS.native_reveal:
                empty = "(NB%(8) OR NB%(9))=0"
            checks = tuple(empty if check == "W%=0" else check
                           for check in checks)
        return HARNESS.basic(
            [*([(55100, 55100)] if 52400 in HARNESS.lines else []),
             (3200, 3200), (5000, 8010 if HARNESS.native_reveal else 8160), (12000, 12020 if HARNESS.floyd else 12000), (17000, 17050), *loader_sections(),
             *([(15110, 15120)] if HARNESS.packed_board else [])],
            5000,
            setup=board_setup(mines, start=start, flags=flags, revealed=revealed),
            exits={2915: "QE%=1", 3000: "QE%=0", 12200: "QE%=2"},
            checks=checks,
        )

    def assert_reveal(self, snapshot, mines, flags, opened):
        counts = count_neighbors(mines)
        for (x, y), count in zip(TILES, counts, strict=True):
            state = 1 if (x, y) in mines else 2 if (x, y) in opened else 0
            display = (48 + count if count else 32) if state == 2 else int((x, y) in flags)
            self.assertEqual(snapshot.field(x, y, 0), state, (x, y))
            self.assertEqual(snapshot.field(x, y, 1), display, (x, y))
            self.assertEqual(snapshot.field(x, y, 2), count, (x, y))

    def test_blank_flood_respects_flags_and_counts_each_tile_once(self):
        mines = {(20, 0), (20, 4), (20, 7), (31, 7)}
        start = (1, 1)
        flags = {(0, 0), (0, 1), (20, 0)}
        revealed = {(2, 2)}
        opened = flood_oracle(mines, flags, revealed, [start])
        remaining = CELLS - len(mines) - len(opened)
        snapshot = self.run_reveal(
            mines, start, flags=flags, revealed=revealed,
            checks=(f"MC%={remaining}", "W%=0", "QE%=1"),
        )
        self.assert_reveal(snapshot, mines, flags, opened)

    def test_numbered_reveal_opens_only_one_tile(self):
        mines = {(0, 0)}
        start = (1, 1)
        snapshot = self.run_reveal(mines, start, checks=("MC%=254", "W%=0", "QE%=1"))
        self.assert_reveal(snapshot, mines, (), {start})

    def test_direct_flagged_reveal_changes_nothing(self):
        mines, start = {(2, 2)}, (0, 0)
        snapshot = self.run_reveal(
            mines, start, flags={start}, checks=("MC%=255", "W%=0", "QE%=0")
        )
        self.assert_reveal(snapshot, mines, {start}, ())

    def test_revealing_an_open_blank_changes_nothing(self):
        mines, start = {(2, 2)}, (0, 0)
        snapshot = self.run_reveal(
            mines, start, revealed={start}, checks=("MC%=254", "W%=0", "QE%=0")
        )
        self.assert_reveal(snapshot, mines, (), {start})

    def test_revealing_a_mine_draws_the_loss_board(self):
        mines = {(3, 1), (31, 7)}
        snapshot = self.run_reveal(
            mines, (3, 1), checks=('ME$(1)="   LOSE!"', "MC%=254", "QE%=2")
        )
        for tile in mines:
            self.assertEqual(snapshot.screen[tile[1] * 40 + tile[0] + (8 if left_pane() else 0)], ord("*"))

    def test_revealing_the_last_safe_tile_dispatches_victory(self):
        mines = {(0, 0), (31, 7)}
        start = (1, 1)
        revealed = set(TILES) - mines - {start}
        snapshot = self.run_reveal(
            mines, start, revealed=revealed, checks=('ME$(1)="    WIN!"', "MC%=0", "QE%=2")
        )
        self.assert_reveal(snapshot, mines, (), revealed | {start})

    def test_chord_requires_exact_flag_count(self):
        mines, start = {(0, 0)}, (1, 1)
        for flags in (set(), {(0, 0), (0, 1)}):
            with self.subTest(flags=flags):
                snapshot = self.run_reveal(
                    mines, start, flags=flags, revealed={start},
                    checks=("MC%=254", "W%=0", "QE%=0"),
                )
                self.assert_reveal(snapshot, mines, flags, {start})

    def test_chord_with_correct_flags_reveals_adjacent_safe_tiles(self):
        mines, start = {(0, 0), (31, 7)}, (1, 1)
        flags = {(0, 0), (30, 7)}
        opened = flood_oracle(mines, flags, {start}, neighbors(*start))
        remaining = CELLS - len(mines) - len(opened)
        snapshot = self.run_reveal(
            mines, start, flags=flags, revealed={start},
            checks=(f"MC%={remaining}", "W%=0", "QE%=1"),
        )
        self.assert_reveal(snapshot, mines, flags, opened)

    def test_chord_with_equal_misplaced_flags_triggers_loss(self):
        mines, start = {(0, 0)}, (1, 1)
        snapshot = self.run_reveal(
            mines, start, flags={(1, 0)}, revealed={start},
            checks=('ME$(1)="   LOSE!"', "QE%=2"),
        )
        self.assertEqual(snapshot.screen[8 if left_pane() else 0], ord("*"))
        self.assertEqual(snapshot.field(1, 0, 1), 1)

    def test_flag_toggle_ignores_revealed_cells(self):
        for state, display, expected in ((0, 0, 1), (0, 1, 0), (2, 49, 49)):
            with self.subTest(state=state, display=display):
                if HARNESS.packed_board:
                    before = 129 if state == 2 else 3 + 32 * display
                    after = 129 if state == 2 else 3 + 32 * expected
                    HARNESS.basic(
                        [(3600, 3620), (15110, 15120)], 3600,
                        setup=("GOSUB 15110:DIM S%(127):" + cursor_setup(0, 0), f"POKE VARPTR(S%(0)),{before}"),
                        exits={3000: "QE%=1"},
                        checks=(f"PEEK(VARPTR(S%(0)))={after}", "QE%=1"),
                    )
                    continue
                HARNESS.basic(
                    [(3600, 3620)], 3600,
                    setup=("DIM S%(31,7,2)", f"S%(0,0,0)={state}:S%(0,0,1)={display}"),
                    exits={3000: "QE%=1"},
                    checks=(f"S%(0,0,1)={expected}", f"S%(0,0,0)={state}", "QE%=1"),
                )

    def test_counter_shrinks_from_four_digits_without_touching_board(self):
        if "NI%" not in HARNESS.lines.get(52410, ""):
            self.skipTest("Requires dynamic board counter")
        screen = HARNESS.basic(
            [(17300, 17300)], 17300,
            setup=('YO%=40:PRINT@208,CHR$(255);:MC%=1506:GOSUB 17300:MC%=999',),
        ).screen
        self.assertEqual(screen[200:209], b"     999" + bytes([FLAG]))

    def test_dynamic_board_and_bitmap(self):
        if "NI%" not in HARNESS.lines.get(52410, ""):
            self.skipTest("Requires variable-length board and bitmap")
        for width in (32, 64):
            for height in (8, 16, 24):
                with self.subTest(width=width, height=height):
                    self.check_dynamic_board(width, height)

        # Start in the last bitmap byte, beyond all smaller allocations.
        self.check_dynamic_board(64, 24, corner=True)

    def test_scaled_difficulty_menus(self):
        if 14108 not in HARNESS.lines:
            self.skipTest("Requires area-scaled mine counts")
        with TemporaryDirectory() as folder:
            listing = Path(folder) / "difficulty.DO"
            listing.write_text(project_board(display_program(51, 25, 80)))
            for choice, scale in enumerate((1, 2, 3, 2, 4, 6), 1):
                with self.subTest(choice=choice):
                    maximum = 217 * scale
                    output = HARNESS.run(HARNESS.rom, listing, "0", f" {choice}", "5",
                                         "9\r", f"{maximum+1}\r")
                    menu, prompt, low, high = parse_snapshots(output.stdout.decode())
                    for name, base in (("Easy", 30), ("Medium", 46), ("Hard", 52), ("Classic", 36)):
                        self.assertRegex(menu.screen, rb"%s +\(%d\)" % (name.encode(), base*scale))
                    limits = f"(10-{maximum})".encode()
                    self.assertIn(b"5. Custom " + limits, menu.screen)
                    self.assertIn(limits, prompt.screen)
                    self.assertEqual(prompt.screen, low.screen)
                    self.assertEqual(prompt.screen, high.screen)

    def test_scaled_minefields(self):
        if 14108 not in HARNESS.lines:
            self.skipTest("Requires area-scaled mine counts")
        for width in (32, 64):
            for height in (8, 16, 24):
                scale = width * height // 256
                # Hard is covered by test_dynamic_board_and_bitmap.
                for key, count in (("1", 30*scale), ("2", 46*scale), ("4", 36*scale),
                                   ("510\r", 10), (f"5{217*scale}\r", 217*scale)):
                    with self.subTest(width=width, height=height, mines=count):
                        self.check_dynamic_board(width, height, difficulty=key, expected=count)

    def check_dynamic_board(self, width, height, corner=False, difficulty="3", expected=None):
        cells = width * height
        if expected is None:
            expected = 52 * (cells // 256 if 14108 in HARNESS.lines else 1)
        bitmap_bytes = cells // 64
        stride = 40 if width == 32 else 80
        lines = display_program(171 if width == 32 and height == 16 else 51,
                                16 if width == 32 and height == 16 else 25, stride)
        choice = ""
        if 31500 in lines:
            choice = str(height//8 + (3 if width == 64 else 0))
        else:
            lines[120] = f"BW%={width}:BH%={height}:BO%=8"
        program = project_board(lines)
        with TemporaryDirectory() as folder:
            listing = Path(folder) / "allocated.DO"
            listing.write_text(program)
            moves = "d"*(width//2-1) + "s"*(height//2) if corner else ""
            output = HARNESS.run("--arrays", HARNESS.rom, listing, "0", " "+choice+difficulty, moves+" ", "hh")
        snapshots = iter(output.stdout.decode().splitlines())
        ready, opened, restored = list(zip(*[snapshots]*4, strict=True))
        self.assertEqual(bytes.fromhex(ready[2]), bytes(cells))
        ready_screen = bytes.fromhex(ready[1])
        self.assertEqual(int(ready_screen[200:208]), cells-expected)
        self.assertEqual(ready_screen[208], 239)
        start_bitmap = 16 if HARNESS.native_reveal else 10
        self.assertEqual(bytes.fromhex(ready[3])[start_bitmap:start_bitmap+bitmap_bytes], bytes(bitmap_bytes))
        self.assertEqual(opened[2:], restored[2:])
        board = bytes.fromhex(restored[2])
        nb = bytes.fromhex(restored[3])
        self.assertEqual(len(board), cells)
        if HARNESS.native_reveal:
            self.assertEqual(nb[2:4], bytes(2))
            nb = nb[6:]
        routine_bytes = 386 if HARNESS.native_reveal else (282 if HARNESS.integrated_bounds else 284)
        self.assertEqual(len(nb), 10 + bitmap_bytes + routine_bytes)
        self.assertEqual(nb[8:10], bytes((width, bitmap_bytes)))
        self.assertEqual(nb[10:10+bitmap_bytes], bytes(bitmap_bytes))
        self.assertEqual(nb[:2], b"\xff\xff")
        self.assertFalse(any(tile & 64 for tile in board))

        def nearby(i):
            y, x = divmod(i, width)
            return {r*width+c for r in range(max(y-1, 0), min(y+2, height))
                    for c in range(max(x-1, 0), min(x+2, width))}

        mines = {i for i, tile in enumerate(board) if tile & 16}
        start = cells-1 if corner else ((height-1)//2)*width + width//2
        self.assertEqual(len(mines), expected)
        self.assertFalse(nearby(start) & mines)
        counts = [len(nearby(i) & mines) for i in range(cells)]
        self.assertEqual([tile & 15 for tile in board], counts)
        pending, seen = {start}, set()
        while pending:
            tile = pending.pop()
            seen.add(tile)
            if counts[tile] == 0:
                pending.update(nearby(tile) - seen)
        if cells > 256:
            self.assertGreaterEqual(max(seen), 256)
        self.assertEqual({i for i, tile in enumerate(board) if tile & 128}, seen)
        screen = bytes.fromhex(restored[1])
        remaining = cells - len(seen) - expected
        if HARNESS.native_reveal:
            self.assertEqual(int.from_bytes(bytes.fromhex(restored[3])[:2], "little"), remaining)
        if not remaining:
            # A sparse board can be solved by the opening flood alone.
            self.assertIn(b"WIN!", screen)
            self.assertIn(b"(Y/N)", screen)
            self.assertEqual(opened[1], restored[1])
            return
        self.assertEqual(int(screen[200:208]), remaining)
        for row in range(8):
            for col in range(32):
                tile = row*width+col
                glyph = (48+counts[tile] if counts[tile] else 32) if tile in seen else 239
                self.assertEqual(screen[row*40+8+col], glyph)

    def test_wide_call_arguments_and_bounds(self):
        if not HARNESS.wide_ids:
            self.skipTest("Requires word-sized tile IDs")
        # Supply the larger storage explicitly while game allocation remains 32x8.
        # Protect the last 2x2. A second draw of 255 must fall back to rank 256.
        HARNESS.basic(
            [(4040, 4045), (55100, 55100), *loader_sections()], 4040,
            setup=("BW%=64:BH%=24", HARNESS.geometry, "GOSUB 50000",
                   "DIM S%(767):TX%=0:TS%(1)=255:TS%(2)=1470:TS%(3)=2:TS%(4)=2",
                   "XY%(0)=23*256+63:CALL VARPTR(XY%(3)),0,VARPTR(XY%(0))"),
            exits={4046: "CALL TX%,0,255:CALL TX%,0,255:TS%(1)=1531:CALL TX%,0,1531"},
            checks=("XY%(1)=63*256+62", "XY%(2)=23*256+22", f"NB%({7 if HARNESS.native_reveal else 4})=24*256+64",
                    "TS%(1)=1532", "PEEK(TS%(0)+255)=17", "PEEK(TS%(0)+256)=17",
                    "PEEK(TS%(0)+1533)=17", "PEEK(TS%(0)+1534)=1"),
        )

    def test_basic_geometry_is_independent_of_screen_stride(self):
        if "BW%=" not in HARNESS.lines.get(120, ""):
            self.skipTest("Requires BASIC geometry")
        # Exercise drawing and indexing in isolation from the assembly routines.
        setup = ("BW%=16:BH%=6:BO%=11:YO%=40", HARNESS.geometry)
        screen = HARNESS.basic(
            [(16080, 16180), (17200, 17200)], 16080, setup=setup, return_after=16180,
            checks=("X%=8", "Y%=2", "BC%=96", "XM%=15", "YM%=5"),
        ).screen
        self.assertEqual(screen[5*40+10:5*40+28], b" " + bytes([239])*16 + b" ")
        self.assertEqual(screen[6*40+11], 32)
        HARNESS.basic([(3600, 3620)], 3600, setup=(*setup, "DIM S%(127):X%=15:Y%=5"),
                      exits={3000: "QE%=1"}, checks=("PEEK(VARPTR(S%(0))+95)=32",))

    def test_cursor_moves_and_clamps_at_board_edges(self):
        for line, initial, expected in (
            (3500, (30, 3), (31, 3)), (3500, (31, 3), (31, 3)),
            (3520, (1, 3), (0, 3)), (3520, (0, 3), (0, 3)),
            (3540, (16, 6), (16, 7)), (3540, (16, 7), (16, 7)),
            (3560, (16, 1), (16, 0)), (3560, (16, 0), (16, 0)),
        ):
            with self.subTest(line=line, initial=initial):
                HARNESS.basic(
                    [(line, line)], line, setup=(cursor_setup(*initial),),
                    exits={3000: "QE%=1"}, checks=tuple(cursor_setup(*expected).split(":")),
                )

    def test_preset_and_custom_difficulty_bounds(self):
        prefix = (HARNESS.lines[14108],) if 14108 in HARNESS.lines else ()
        helper = [(32100, 32100)] if 32100 in HARNESS.lines else []
        for preset, count in enumerate((30, 46, 52, 36), 1):
            with self.subTest(preset=preset):
                HARNESS.basic(
                    [(14130, 14130), (15100, 15100), *helper], 14130, setup=(*prefix, f"N%={preset}"),
                    exits={15101: "QE%=1"}, checks=(f"MN%={count}", f"MC%={CELLS-count}"),
                )
        for count in (9, 10, 217, 218):
            with self.subTest(custom=count):
                accepted = 10 <= count <= 217
                HARNESS.basic(
                    [(14300, 14300), (15100, 15100)], 14300, setup=(*prefix, f"MN%={count}"),
                    exits={14250: "QE%=0", 15101: "QE%=1"},
                    checks=(f"QE%={int(accepted)}", f"MC%={CELLS-count if accepted else 0}"),
                )

    def test_confirmation_ignores_other_keys(self):
        for keys, expected in (("xY", 1), ("xN", 0)):
            with self.subTest(keys=keys):
                HARNESS.basic(
                    [(20000, 20040), (24000, 24000)], 20000, keys=keys,
                    setup=("YN%=2",), checks=(f"YN%={expected}",),
                )


class AssemblyAlgorithmTests(unittest.TestCase):
    def queue_step(self, code, entry, params, board, header, state, expand, selected, width):
        # The caller models selection. Check the additional native outputs here.
        prefix = b""
        mode = int(expand)
        if HARNESS.native_reveal:
            prefix = struct.pack("<3H", 256, 56, 0)
            mode = 32 if expand else 49
        start = params - len(prefix)
        ram, _ = HARNESS.assembly(
            code, entry=entry, accumulator=mode, hl=params,
            memory=((start-1, b"\x5a" + prefix + header + b"\xa5"),
                    (board-1, b"\x5a" + state + b"\xa5"),
                    (ALTLCD, b"\xcc" * LCD_BYTES)),
        )
        if HARNESS.native_reveal:
            result = (256, 0, 0)
            if selected >= 0:
                y, x = divmod(selected, width)
                count = state[selected] & 15
                result = (255, 48 + count if count else 32, y*(width*5//4)+x+8)
            self.assertEqual(ram[start-1:params], b"\x5a" + struct.pack("<3H", *result))
        else:
            self.assertEqual(ram[start-1], 0x5a)
        self.assertEqual(ram[ALTLCD:ALTLCD + LCD_BYTES], b"\xcc" * LCD_BYTES)
        return ram

    def test_native_reveal_direct(self):
        if not HARNESS.native_reveal:
            self.skipTest("Requires native tile processing")
        entry, plane = 0xa0f0, 0xb2fa
        code = HARNESS.relocated(52400, entry)
        for tile in (0, 255, 256, 1535):
            for value in (0, 1, 8, 16, 25):
                with self.subTest(tile=tile, value=value):
                    header = struct.pack("<5H", tile, plane, 63, 1472, 64+24*256)
                    before = struct.pack("<3H", 256, 56, 123) + header
                    ram, _ = HARNESS.assembly(
                        code, entry=entry, accumulator=0, hl=BUFFER+6,
                        memory=((BUFFER-1, b"\x5a"+before+b"\xa5"),
                                (plane+tile-1, bytes((90, value, 165)))),
                    )
                    if value & 16:
                        result = (256, 1, 123)
                    else:
                        y, x = divmod(tile, 64)
                        result = (255, 48+value if value else 32, y*80+x+8)
                        value |= 128
                    after = struct.pack("<3H", *result) + header
                    self.assertEqual(ram[BUFFER-1:BUFFER+len(after)+1], b"\x5a"+after+b"\xa5")
                    self.assertEqual(ram[plane+tile-1:plane+tile+2], bytes((90, value, 165)))

    def test_group_bitmap_and_pending_tiles(self):
        if not uses_bitmap():
            self.skipTest("Requires bitmap traversal")
        entry, board = 0xa0e0, 0xb2fa
        code = HARNESS.relocated(52400, entry)

        def summary(state):
            bits = 0
            for index, tile in enumerate(state):
                if tile & 64:
                    bits |= 1 << (index // 8)
            return bits.to_bytes(4, "little")

        def step(state, center=None):
            expected = state.copy()
            bounds = bytes(4)
            if center is not None:
                x, y = center
                bounds = bytes((max(0, x - 1), min(WIDTH - 1, x + 1),
                                max(0, y - 1), min(HEIGHT - 1, y + 1)))
                for col, row in neighbors(x, y):
                    index = row * WIDTH + col
                    if expected[index] < 32:
                        expected[index] |= 64
            selected = max((i for i, tile in enumerate(expected) if tile & 64), default=-1)
            if selected >= 0:
                expected[selected] &= ~64
            if HARNESS.wide_ids:
                bounds += bytes((WIDTH, CELLS // 64))
            current = -1
            if HARNESS.integrated_bounds:
                current = y * WIDTH + x if center else -1
                bounds = struct.pack("<HHBB", WIDTH-1, CELLS-WIDTH, WIDTH, CELLS//64)
            params = struct.pack("<hH", current, board) + bounds + summary(state)
            ram = self.queue_step(code, entry, BUFFER, board, params, state,
                                  center is not None, selected, WIDTH)
            if HARNESS.native_reveal and selected >= 0:
                expected[selected] |= 128
            output = struct.pack("<hH", selected, board) + bounds + summary(expected)
            self.assertEqual(ram[BUFFER:BUFFER + len(output) + 1], output + b"\xa5")
            self.assertEqual(ram[board - 1:board + CELLS + 1], b"\x5a" + expected + b"\xa5")
            self.assertEqual(ram[ALTLCD:ALTLCD + LCD_BYTES], b"\xcc" * LCD_BYTES)
            return expected

        for x, y in TILES:
            with self.subTest(center=(x, y)):
                state = bytearray(i % 9 for i in range(CELLS))
                state[y * WIDTH + x] = 128
                if x % 2:
                    adjacent = sorted(neighbors(x, y) - {(x, y)})
                    for (col, row), mask in zip(adjacent, (32, 64, 128)):
                        state[row * WIDTH + col] |= mask
                step(state, (x, y))

        state = bytearray([64] * CELLS)
        for _ in range(CELLS + 1):
            state = step(state)

    def test_queue_neighbors_in_row_order_with_guards(self):
        if uses_bitmap():
            self.skipTest("This revision uses a group bitmap")

        if 52400 not in HARNESS.lines:
            self.skipTest("This revision traverses neighbors in BASIC")
        entry, board, stack = 0xa0e0, 0xb2fa, 0xbcfc
        code = HARNESS.machine_code(52400) + HARNESS.machine_code(52401)
        offsets = HARNESS.machine_code(52402)
        self.assertEqual(offsets[-1], 0)
        for operand, target in zip(offsets[:-1:2], offsets[1:-1:2], strict=True):
            self.assertEqual(struct.unpack_from("<H", code, operand)[0], target)
            struct.pack_into("<H", code, operand, entry + target)

        for x, y in TILES:
            with self.subTest(x=x, y=y):
                bounds = bytes((max(0, x-1), min(WIDTH-1, x+1),
                                max(0, y-1), min(HEIGHT-1, y+1)))
                initial = bytearray(i % 9 for i in range(CELLS))
                initial[y * WIDTH + x] = 128
                adjacent = sorted(row * WIDTH + col for col, row in neighbors(x, y)
                                  if (col, row) != (x, y))
                if x % 2:
                    for index, mask in zip(adjacent, (32, 64, 128)):
                        initial[index] |= mask
                expected = initial.copy()
                queued = bytearray()
                for index in adjacent:
                    if initial[index] < 32:
                        expected[index] |= 64
                        queued.append(index)
                params = struct.pack("<HH", stack, board) + bounds
                ram, _ = HARNESS.assembly(
                    code, entry=entry, hl=BUFFER,
                    memory=((BUFFER, params),
                            (board-1, b"\x5a" + initial + b"\xa5"),
                            (stack-1, b"\x5a" + bytes([0xa5]) * 9)),
                )
                self.assertEqual(ram[board-1:board+CELLS+1], b"\x5a" + expected + b"\xa5")
                self.assertEqual(ram[stack-1:stack+9], b"\x5a" + queued + bytes([0xa5]) * (9-len(queued)))
                self.assertEqual(ram[BUFFER:BUFFER+8], struct.pack("<H", stack+len(queued)) + params[2:])

    def test_decoder_round_trips_every_byte(self):
        if 56500 not in HARNESS.lines:
            self.skipTest("This source revision loads decimal DATA")
        code = HARNESS.machine_code(56500)
        source, destination = 0xb2f0, 0xb5f0
        struct.pack_into("<H", code, 10, destination)
        if HARNESS.sixbit_loader:
            struct.pack_into("<H", code, 38, CODE + 19)
            struct.pack_into("<H", code, 42, CODE + 12)
        else:
            struct.pack_into("<H", code, 32, CODE + 12)
        cases = [b"", b"\x80", b"\xfe\xff", bytes(range(127)), bytes(range(127, 254))]
        if HARNESS.sixbit_loader:
            cases.extend(bytes(range(n)) for n in (3, 4, 5, 189, 190, 191))
        for values in cases:
            with self.subTest(length=len(values)):
                if HARNESS.sixbit_loader:
                    encoded = sixbit.encode(values).encode("ascii")
                else:
                    encoded = bytes(ord("A") + nibble for value in values
                                    for nibble in (value >> 4, value & 15))
                descriptor = struct.pack("<BH", len(encoded), source)
                ram, _ = HARNESS.assembly(
                    code, hl=BUFFER,
                    memory=((BUFFER, descriptor), (source, encoded),
                            (destination - 1, b"\x5a" + bytes(len(values)) + b"\xa5")),
                )
                self.assertEqual(ram[destination - 1 : destination + len(values) + 1],
                                 b"\x5a" + values + b"\xa5")
                self.assertEqual(ram[source : source + len(encoded)], encoded)
                self.assertEqual(ram[BUFFER : BUFFER + len(descriptor)], descriptor)

    def test_relocator_patches_only_operands_across_page_boundary(self):
        if 52500 not in HARNESS.lines:
            self.skipTest("This source revision relocates jumps in BASIC")
        code = HARNESS.machine_code(52500)
        loop = 8 if HARNESS.native_reveal else 6
        struct.pack_into("<H", code, 24 + loop, CODE + loop)
        base = 0xb0f0
        for pairs in ((), ((15, 30), (29, 2), (35, 0))):
            with self.subTest(pairs=pairs):
                original = bytearray(b"\xcc" * (349 if HARNESS.native_reveal else 40))
                expected = original.copy()
                for operand, target in pairs:
                    struct.pack_into("<H", original, operand, target)
                    struct.pack_into("<H", expected, operand, base + target)
                table = bytes(offset for pair in pairs for offset in pair) + b"\x00"
                ram, _ = HARNESS.assembly(
                    code, accumulator=174 if HARNESS.native_reveal else len(original), hl=base,
                    memory=((base - 1, b"\x5a" + original + table + b"\xa5"),),
                )
                self.assertEqual(ram[base - 1 : base + len(original) + len(table) + 1],
                                 b"\x5a" + expected + table + b"\xa5")

    def test_count_adjacency_for_each_tile_and_a_dense_mine_list(self):
        if not HARNESS.floyd and 55000 not in HARNESS.lines:
            self.skipTest("This source revision counts adjacency in BASIC")
        dense_board = TILES[:109] + TILES[-108:]
        if HARNESS.floyd:
            dense_board = tuple(tile for tile in TILES if tile not in neighbors(16, 3))[:217]
        layouts = [(), dense_board] + [(tile,) for tile in TILES]
        for mines in layouts:
            with self.subTest(count=len(mines), first=next(iter(mines), None)):
                counts, _ = HARNESS.adjacency(mines)
                self.assertEqual(counts, count_neighbors(set(mines)))

    def test_calculate_bounds_for_every_coordinate(self):
        code = HARNESS.machine_code(50000)
        for x, y in TILES:
            with self.subTest(x=x, y=y):
                original = bytes((0x5a, x, y, 0, 0, 0, 0, 0xa5))
                ram, _ = HARNESS.assembly(code, hl=BUFFER, memory=((BUFFER - 1, original),))
                expected = bytes((
                    0x5a, x, y, max(0, x - 1), min(31, x + 1),
                    max(0, y - 1), min(7, y + 1), 0xa5,
                ))
                self.assertEqual(ram[BUFFER - 1 : BUFFER + 7], expected)

    def test_generate_tile_array_at_two_code_addresses(self):
        if HARNESS.packed_board:
            self.assertNotIn(51000, HARNESS.lines)
            return
        for entry in (CODE, CODE + 0x100):
            with self.subTest(entry=hex(entry)):
                code = HARNESS.machine_code(51000)
                # BASIC 4013 patches both branch operands with VARPTR(MG%(3)).
                for offset in (14, 22):
                    struct.pack_into("<H", code, offset, entry + 6)
                ram, _ = HARNESS.assembly(
                    code, entry=entry, hl=BUFFER,
                    memory=((BUFFER - 1, b"\x5a" + bytes(512) + b"\xa5"),),
                )
                coordinates = bytes(value for tile in TILES for value in tile)
                self.assertEqual(ram[BUFFER - 1 : BUFFER + 513], b"\x5a" + coordinates + b"\xa5")

    def test_selector_returns_the_eligible_rank_without_mutating_the_pool(self):
        if 52002 in HARNESS.lines:
            self.skipTest("This revision records the mine in the selector")
        masks = (
            (set(), (0, 1, 254, 255)),
            ({0, 1, 2, 32, 33, 34, 64, 65, 66}, range(247)),
            (set(range(0, 256, 2)), (0, 1, 63, 127)),
            (set(range(255)), (0,)),
        )
        code = HARNESS.machine_code(52000)
        # BASIC 4066 patches the output pointer and the loop destination.
        struct.pack_into("<H", code, 2, RESULT)
        struct.pack_into("<H", code, 30, CODE + 8)
        for excluded, ranks in masks:
            pool = bytes(
                value
                for index, tile in enumerate(TILES)
                for value in ((255, 255) if index in excluded else tile)
            )
            eligible = [index for index in range(CELLS) if index not in excluded]
            for rank in ranks:
                with self.subTest(excluded=len(excluded), rank=rank):
                    ram, _ = HARNESS.assembly(
                        code, accumulator=rank, hl=BUFFER,
                        memory=((BUFFER - 1, b"\x5a" + pool + b"\xa5"),
                                (RESULT - 1, b"\x5a\x00\x00\xa5")),
                    )
                    self.assertEqual(struct.unpack_from("<H", ram, RESULT)[0], eligible[rank])
                    self.assertEqual(ram[RESULT - 1], 0x5a)
                    self.assertEqual(ram[RESULT + 2], 0xa5)
                    self.assertEqual(ram[BUFFER - 1 : BUFFER + 513], b"\x5a" + pool + b"\xa5")

    def test_floyd_collisions_and_protected_rows(self):
        if not HARNESS.floyd:
            self.skipTest("Requires Floyd placement")
        for start in TILES:
            eligible = [tile for tile in TILES if tile not in neighbors(*start)]
            # Repeat rank zero to force fallback, then sample across all rows.
            draws = [0, 0] + [(i * 73) % (j + 1)
                              for i, j in enumerate(range(len(eligible) - 215, len(eligible)))]
            mines = set()
            for j, rank in enumerate(draws, len(eligible) - len(draws)):
                mines.add(eligible[j] if eligible[rank] in mines else eligible[rank])
            board, _ = HARNESS.floyd_draws(start, draws)
            expected = bytes(32 + 16 * (tile in mines) + count
                             for tile, count in zip(TILES, count_neighbors(mines), strict=True))
            self.assertEqual(board, expected, start)

    def test_wide_geometry(self):
        if not HARNESS.wide_ids:
            self.skipTest("Requires word-sized tile IDs")
        entry, plane, params = 0xa0f0, 0xb1fa, 0xbc00
        place = HARNESS.placement_code(entry, params)
        queue = HARNESS.relocated(52400, entry)
        for width, height in ((32, 16), (32, 24), (64, 8), (64, 16), (64, 24)):
            cells = width * height
            stride = 40 if width == 32 else 80
            bounds = HARNESS.machine_code(50000)
            bounds[15], bounds[31] = 257-width, 257-height

            def footprint(tile):
                y, x = divmod(tile, width)
                return {i for i in range(cells)
                        if abs(i % width-x) <= 1 and abs(i // width-y) <= 1}

            for tile in (0, width-1, 254, 255, 256, 257, cells-width, cells-1):
                with self.subTest(shape=(width, height), tile=tile):
                    y, x = divmod(tile, width)
                    ram, _ = HARNESS.assembly(bounds, hl=params, memory=((params, bytes((x, y))),))
                    limits = ram[params+2:params+6]
                    self.assertEqual(limits, bytes((max(0, x-1), min(width-1, x+1),
                                                    max(0, y-1), min(height-1, y+1))))
                    # Include pending groups on both sides of the 255/256 boundary.
                    pending = {7, 255, 256, cells-2}
                    flags = {tile, 254}
                    pending -= flags
                    initial = bytes(64*(i in pending) + 32*(i in flags) for i in range(cells))
                    def bitmap(ids):
                        bits = sum(1 << group for group in {i // 8 for i in ids})
                        return bits.to_bytes(cells // 64, "little")

                    if HARNESS.integrated_bounds:
                        limits = struct.pack("<HH", width-1, cells-width)
                    header = struct.pack("<H", plane) + limits + bytes((width, cells // 64))
                    revealed = set()
                    for expand in (1, 0, 0):
                        current = tile if expand and HARNESS.integrated_bounds else -1
                        before = struct.pack("<h", current) + header + bitmap(pending)
                        if expand:
                            pending |= footprint(tile) - flags
                        selected = max(pending)
                        ram = self.queue_step(queue, entry, params, plane, before, initial,
                                              expand, selected, width)
                        pending.remove(selected)
                        after = struct.pack("<h", selected) + header + bitmap(pending)
                        if HARNESS.native_reveal:
                            revealed.add(selected)
                        initial = bytes(64*(i in pending) + 32*(i in flags) + 128*(i in revealed)
                                        for i in range(cells))
                        self.assertEqual(ram[params:params+len(after)+1], after+b"\xa5")
                        self.assertEqual(ram[plane-1:plane+cells+1], b"\x5a"+initial+b"\xa5")

                    # Force a long scan including the first and last cells.
                    state = bytes(16*(i == tile) for i in range(cells))
                    header = struct.pack("<6H", plane, 65535, stride, 0, 0, width)
                    ram, _ = HARNESS.assembly(place, entry=entry, accumulator=1,
                                              memory=((params, header), (plane, state)))
                    self.assertEqual(struct.unpack_from("<3H", ram, params+2),
                                     (tile, stride, y*stride+x))
                    self.assertEqual(ram[plane:plane+cells], state)

            for start in (0, 255, 256, cells//2+width//2, cells-1):
                with self.subTest(shape=(width, height), opening=start):
                    eligible = sorted(set(range(cells)) - footprint(start))
                    # Carry j through 255. Try both boundary ranks and force collisions.
                    draws = [0, 0, 255, 256] + [(j*73+5) % (j+1) for j in range(258, len(eligible))]
                    mines = set()
                    for j, rank in enumerate(draws, 254):
                        mines.add(eligible[j] if eligible[rank] in mines else eligible[rank])
                    expected = bytearray([32] * cells)
                    for mine in mines:
                        expected[mine] |= 16
                        for neighbor in footprint(mine):
                            expected[neighbor] += 1
                    board, _ = HARNESS.floyd_draws((start % width, start // width), draws, width, height)
                    self.assertEqual(board, expected)

    def test_loss_iterator_screen_offsets(self):
        if not HARNESS.floyd:
            self.skipTest("Requires list-free loss")
        entry = 0xa0f0
        code = HARNESS.placement_code(entry, RESULT)
        for stride in (40, 80):
            for previous, tile in ((255, 0), (0, 31), (31, 32), (32, 255)):
                state = bytes(32 + 16 * (i == tile) for i in range(256))
                if HARNESS.wide_ids and previous == 255:
                    previous = 65535
                ram, _ = HARNESS.assembly(code, entry=entry, accumulator=255, hl=RESULT, memory=(
                    (RESULT, struct.pack("<6H", BUFFER, previous, stride, 65535, 0, 32)),
                    (BUFFER, state),
                ))
                expected = (BUFFER, tile, stride, tile % 32 + tile // 32 * stride)
                self.assertEqual(struct.unpack_from("<4H", ram, RESULT), expected)
                self.assertEqual(ram[BUFFER:BUFFER + 256], state)

    def test_packed_selector_preserves_flags_and_records_tile_ids(self):
        if not HARNESS.packed_board or HARNESS.floyd:
            self.skipTest("Requires the packed board")
        entry, plane, cursor = 0xa0f0, 0xb8f0, 0xbcff
        code = HARNESS.machine_code(52000) + HARNESS.machine_code(52001)
        offsets = HARNESS.machine_code(52002)
        self.assertEqual(offsets[-1], 0)
        for operand, destination in zip(offsets[:-1:2], offsets[1:-1:2], strict=True):
            self.assertEqual(struct.unpack_from("<H", code, operand)[0], destination)
            struct.pack_into("<H", code, operand, entry + destination)

        for protected, mines, ranks in (
            (set(), set(), (0, 255)),
            ({0, 1, 2, 32, 33, 34, 64, 65, 66}, {31, 127}, range(245)),
            (set(range(255)), set(), (0,)),
        ):
            state = bytes(0x20 | (0x40 if i in protected else 0) | (0x10 if i in mines else 0)
                          for i in range(CELLS))
            eligible = [i for i in range(CELLS) if i not in protected and i not in mines]
            for rank in ranks:
                with self.subTest(rank=rank, protected=len(protected), mines=len(mines)):
                    index = eligible[rank]
                    ram, _ = HARNESS.assembly(
                        code, entry=entry, accumulator=rank, hl=RESULT,
                        memory=(
                            (RESULT, struct.pack("<2H", plane, cursor)),
                            (plane - 1, b"\x5a" + state + b"\xa5"),
                            (cursor - 1, b"\x5a\xff\xa5"),
                        ),
                    )
                    expected = bytearray(state)
                    expected[index] |= 0x10
                    self.assertEqual(ram[plane - 1:plane + CELLS + 1], b"\x5a" + expected + b"\xa5")
                    self.assertEqual(ram[cursor - 1:cursor + 2], bytes((0x5a, index, 0xa5)))
                    self.assertEqual(struct.unpack_from("<2H", ram, RESULT), (plane, cursor + 1))

    def test_selector_records_the_mine_and_advances_both_cursors(self):
        if HARNESS.packed_board:
            self.skipTest("This revision uses the packed mine list")

        if 52002 not in HARNESS.lines:
            self.skipTest("This revision records mines in BASIC")
        entry, plane, x_cursor, y_cursor = 0xa0f0, 0xb801, 0xbcff, 0xbeff
        code = HARNESS.machine_code(52000) + HARNESS.machine_code(52001)
        offsets = HARNESS.machine_code(52002)
        self.assertEqual(offsets[-1], 0)
        for operand, destination in zip(offsets[:-1:2], offsets[1:-1:2], strict=True):
            self.assertEqual(struct.unpack_from("<H", code, operand)[0], destination)
            struct.pack_into("<H", code, operand, entry + destination)

        for excluded, ranks in (
            (set(), (0, 255)),
            ({0, 1, 2, 32, 33, 34, 64, 65, 66}, range(247)),
            (set(range(255)), (0,)),
        ):
            pool = bytes(value for i, tile in enumerate(TILES)
                         for value in ((255, 255) if i in excluded else tile))
            eligible = [index for index in range(CELLS) if index not in excluded]
            for rank in ranks:
                with self.subTest(excluded=len(excluded), rank=rank):
                    index = eligible[rank]
                    x, y = TILES[index]
                    initial = bytes(2 * CELLS)
                    ram, _ = HARNESS.assembly(
                        code, entry=entry, accumulator=rank, hl=RESULT,
                        memory=(
                            (RESULT, struct.pack("<4H", BUFFER, plane, x_cursor, y_cursor)),
                            (BUFFER - 1, b"\x5a" + pool + b"\xa5"),
                            (plane - 1, b"\x5a" + initial + b"\xa5"),
                            (x_cursor - 1, b"\x5a\xff\xff\xa5"),
                            (y_cursor - 1, b"\x5a\xff\xff\xa5"),
                        ),
                    )
                    slot = 2 * index
                    self.assertEqual(
                        ram[BUFFER - 1 : BUFFER + 513],
                        b"\x5a" + pool[:slot] + b"\xff\xff" + pool[slot + 2:] + b"\xa5",
                    )
                    status = bytearray(initial)
                    status[slot] = 1
                    self.assertEqual(
                        ram[plane - 1 : plane + len(initial) + 1], b"\x5a" + status + b"\xa5"
                    )
                    for cursor, coordinate in ((x_cursor, x), (y_cursor, y)):
                        self.assertEqual(ram[cursor - 1 : cursor + 3], bytes((0x5a, coordinate, 0, 0xa5)))
                    self.assertEqual(
                        struct.unpack_from("<4H", ram, RESULT),
                        (BUFFER, plane, x_cursor + 2, y_cursor + 2),
                    )

    def test_lcd_copy_preserves_both_buffer_boundaries(self):
        if left_pane():
            self.skipTest("Legacy ALTLCD routine")
        screen = bytes(index % 256 for index in range(LCD_BYTES))
        ram, _ = HARNESS.assembly(
            HARNESS.machine_code(53000), entry=63211,
            memory=((ALTLCD - 1, b"\x5a" + bytes(LCD_BYTES) + screen + b"\xa5"),),
        )
        self.assertEqual(ram[ALTLCD - 1 : LCD + LCD_BYTES + 1], b"\x5a" + screen * 2 + b"\xa5")

    def test_alt_lcd_print_restores_all_rows_using_rom_output(self):
        if left_pane():
            self.skipTest("Legacy ALTLCD routine")
        screen = b"".join(bytes((ord("A") + row,)) * 39 + bytes((ord("0") + row,))
                          for row in range(8))
        ram, _ = HARNESS.assembly(
            HARNESS.machine_code(54000), entry=63231, memory=((ALTLCD, screen),), lcd=True,
        )
        self.assertEqual(ram[LCD : LCD + LCD_BYTES], screen)
        self.assertEqual(ram[ALTLCD : ALTLCD + LCD_BYTES], screen)


    def test_board_row_formats_tiles_without_touching_board_or_guards(self):
        if not left_pane():
            self.skipTest("Requires board row formatter")
        entry = 0xa0f0
        data = HARNESS.machine_code(52450)
        end = 51 if HARNESS.native_reveal else 50
        code, offsets = data[:end], data[end:]
        self.assertEqual(offsets[-1], 0)
        for operand, target in zip(offsets[:-1:2], offsets[1:-1:2], strict=True):
            self.assertEqual(struct.unpack_from("<H", code, operand)[0], target)
            struct.pack_into("<H", code, operand, entry + target)
        states = bytes([0, 16, 32, 48, 128, *range(129, 137), 9, 57, 25] * 2)
        expected = bytes([239, 239, 255, 255, 32, *range(49, 57), 239, 255, 239] * 2)
        ram, _ = HARNESS.assembly(code, entry=entry, hl=RESULT, memory=(
            (RESULT, struct.pack("<HHBH", BUFFER, RESULT + 4, len(states), 0xb5f0)),
            (BUFFER, states), (0xb5ef, bytes([0xcc]) * 34),
        ))
        self.assertEqual(ram[BUFFER:BUFFER + 32], states)
        self.assertEqual(ram[0xb5ef:0xb611], b"\xcc" + expected + b"\xcc")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--source", type=Path, default=SOURCE, help="BASIC listing to test")
    args, unittest_args = parser.parse_known_args()
    HARNESS = AlgorithmHarness(args.runner, args.rom, args.source)
    unittest.main(argv=[__file__, *unittest_args])
