"""Run isolated production BASIC lines and embedded 8085 DATA in the ROM runner."""

import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from check_model100 import START, neighbors, parse_snapshots

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import sixbit

SOURCE = Path(__file__).resolve().parents[1] / "src" / "TSWEEP.DO"
CHECK_LINE = 60000
POLL_LINE = 65000


class AlgorithmHarness:
    def __init__(self, runner, rom, source=SOURCE):
        self.runner = runner.resolve()
        self.rom = rom.resolve()
        self.lines = {}
        for line in source.read_text().splitlines():
            if line.strip():
                number, statement = line.split(maxsplit=1)
                self.lines[int(number)] = statement

    def run(self, *arguments):
        result = subprocess.run(
            [self.runner, *arguments], capture_output=True, timeout=20
        )
        if result.returncode:
            raise AssertionError(result.stderr.decode(errors="replace").strip())
        return result

    def basic(self, sections, entry, *, setup=(), checks=(), return_after=None,
              exits=None, clock=0, keys=""):
        program = {1: "GOTO 59000"}

        def add(number, statement):
            if number in program or number > POLL_LINE:
                raise ValueError(f"Fixture line {number} overlaps another line")
            program[number] = statement

        for start, end in sections:
            if start not in self.lines or end not in self.lines or start > end:
                raise ValueError(f"Invalid production line range {start}–{end}")
            for number, statement in self.lines.items():
                if start <= number <= end:
                    add(number, statement)
        if entry not in program:
            raise ValueError(f"Entry line {entry} was not loaded")
        if return_after is not None:
            if return_after not in program:
                raise ValueError(f"Missing production line {return_after}")
            add(return_after + 1, "RETURN")
        for number, statements in (exits or {}).items():
            add(number, f"{statements}:GOTO {CHECK_LINE}")

        if "BW%=" in self.lines.get(120, ""):
            setup = (self.lines[95], self.lines[120], self.geometry, *setup)
        for number, statement in enumerate(setup, 59000):
            add(number, statement)
        call_line = 59000 + len(setup)
        if call_line + 1 >= CHECK_LINE:
            raise ValueError("Fixture setup is too long")
        if exits:
            add(call_line, f"GOTO {entry}")
        else:
            add(call_line, f"GOSUB {entry}")
            add(call_line + 1, f"GOTO {CHECK_LINE}")
        for index, expression in enumerate(checks):
            number = CHECK_LINE + index * 2
            add(number, f"IF ({expression}) THEN {number + 2}")
            add(number + 1, f'PRINT @ 32,"FAIL{index:03}";:GOTO {POLL_LINE}')
        add(CHECK_LINE + 2 * len(checks), 'PRINT @ 32,"PASS";')
        add(POLL_LINE, f"QA$=INKEY$:GOTO {POLL_LINE}")

        with TemporaryDirectory() as folder:
            listing = Path(folder) / "fixture.DO"
            listing.write_text("".join(
                f"{number} {statement}\n" for number, statement in sorted(program.items())
            ))
            result = self.run(self.rom, listing, str(clock), keys)
            snapshot, = parse_snapshots(result.stdout.decode())
        marker = snapshot.screen[32:39]
        if marker.startswith(b"FAIL"):
            expression = checks[int(marker[4:7])]
            raise AssertionError(f"BASIC expression failed: {expression}")
        if not marker.startswith(b"PASS"):
            raise AssertionError("BASIC routine did not reach the fixture assertions")
        return snapshot

    @property
    def native_reveal(self):
        return "NB%(5)=XM%" in self.lines.get(52502, "")

    @property
    def sixbit_loader(self):
        return self.native_reveal or "XY%(59)" in self.lines.get(56510, "")

    @property
    def integrated_bounds(self):
        return self.native_reveal or "NB%(2)=XM%" in self.lines.get(52502, "")

    def machine_code(self, line):
        statement = self.lines[line]
        if statement.startswith('DATA "'):
            # Colon and comma are valid symbols inside quoted DATA.
            statement = statement[:statement.index('"', 6)+1]
        else:
            statement = statement.split(":", 1)[0]
        if not statement.startswith("DATA "):
            raise ValueError(f"Expected a DATA statement at BASIC line {line}")
        data = statement[5:].strip()
        if data.startswith('"'):
            if self.sixbit_loader:
                return sixbit.decode(data[1:-1])
            nibbles = str.maketrans("ABCDEFGHIJKLMNOP", "0123456789ABCDEF")
            return bytearray.fromhex(data[1:-1].translate(nibbles))
        return bytearray(int(token) for token in data.split(","))

    def assembly(self, code, *, entry=0xa000, accumulator=0, hl=0, memory=(), lcd=False):
        with TemporaryDirectory() as folder:
            patches = Path(folder) / "patches.bin"
            patches.write_bytes(b"".join(
                struct.pack("<HH", address, len(data)) + data
                for address, data in ((entry, code), *memory)
            ))
            args = ("--lcd",) if lcd else ()
            result = self.run(
                "--call", self.rom, patches, hex(entry), str(accumulator), hex(hl), *args
            )
        ram = result.stdout
        if len(ram) != 0x8000:
            raise AssertionError(f"Expected 32 KiB of RAM, received {len(ram)} bytes")
        return bytes(0x8000) + ram, int(result.stderr)

    @property
    def geometry(self):
        return self.lines[50005 if 50005 in self.lines else 125]

    @property
    def packed_board(self):
        return self.lines.get(16070, "").startswith(("DIM S%(127)", r"DIM S%(BC%\2-1)"))

    @property
    def wide_ids(self):
        return "TS%(6)" in self.lines.get(52010, "")

    @property
    def floyd(self):
        return self.wide_ids or "TS%(5)" in self.lines.get(52010, "")

    def relocated(self, line, entry):
        parts = 3 if self.wide_ids else 2
        if line == 52400 and self.native_reveal:
            parts = 4
        code = bytearray().join(self.machine_code(line+i) for i in range(parts))
        offsets = self.machine_code(line+parts)
        if not offsets or offsets[-1] != 0:
            raise AssertionError(f"Missing relocation terminator at {line}")
        for operand, target in zip(offsets[:-1:2], offsets[1:-1:2], strict=True):
            if struct.unpack_from("<H", code, operand)[0] != target:
                raise AssertionError(f"Wrong jump at {line} byte {operand}")
            struct.pack_into("<H", code, operand, entry + target)
        return code

    def placement_code(self, entry, params):
        code = self.relocated(52000, entry)
        if self.wide_ids:
            struct.pack_into("<H", code, 2, params)
        return code

    def floyd_draws(self, start, draws, columns=32, rows=8):
        entry, plane, params = 0xa8f0, 0xb1e1, 0xbb00
        x, y = start
        left, top = max(x-1, 0), max(y-1, 0)
        width, height = min(columns, x+2)-left, min(rows, y+2)-top
        cells = columns * rows
        limit = cells - width * height
        header = struct.pack("<5H", plane, limit-len(draws), columns*top+left, width, height)
        if self.wide_ids:
            header += bytes((columns, rows-1))
        # LXI H,argument / MVI A,mode or rank / CALL entry for each draw.
        driver = bytearray()
        for rank in draws:
            hl, a = (rank, 0) if self.wide_ids else (params, rank)
            driver.extend(struct.pack("<BHBBBH", 0x21, hl, 0x3e, a, 0xcd, entry))
        driver.append(0xc9)
        ram, cycles = self.assembly(driver, entry=0xc000, memory=(
            (entry, self.placement_code(entry, params)), (params, header),
            (plane - 1, b"\x5a" + bytes([32]) * cells + b"\xa5"),
        ))
        if ram[plane - 1] != 0x5a or ram[plane + cells] != 0xa5:
            raise AssertionError("Placement wrote outside the board")
        if struct.unpack_from("<H", ram, params + 2)[0] != limit:
            raise AssertionError("Wrong final Floyd bound")
        return ram[plane:plane + cells], cycles

    def adjacency(self, mines):
        if self.floyd:
            # Ascending distinct ranks are valid Floyd draws for any fixed subset.
            start = next((tile for tile in [START] + [(i % 32, i // 32) for i in range(256)]
                          if not neighbors(*tile).intersection(mines)), None)
            if start is None:
                raise ValueError("Mine layout leaves no legal opening")
            protected = neighbors(*start)
            eligible = [(i % 32, i // 32) for i in range(256) if (i % 32, i // 32) not in protected]
            board, cycles = self.floyd_draws(start, sorted(eligible.index(tile) for tile in mines))
            for i, state in enumerate(board):
                if state & 0xf0 != 32 + 16 * ((i % 32, i // 32) in mines):
                    raise AssertionError("Wrong mine or flag bit")
            return tuple(tile & 15 for tile in board), cycles

        entry = 0xa0df  # Jump destinations span two pages.
        plane, parameters, mine_list = 0xb1e1, 0xb400, 0xb500
        code = self.machine_code(55000) + self.machine_code(55001)
        offsets = self.machine_code(55002)
        if not offsets or offsets[-1] != 0:
            raise AssertionError("Missing adjacency relocation terminator")
        for operand, destination in zip(offsets[:-1:2], offsets[1:-1:2], strict=True):
            if struct.unpack_from("<H", code, operand)[0] != destination:
                raise AssertionError(f"Wrong adjacency jump offset at byte {operand}")
            struct.pack_into("<H", code, operand, entry + destination)

        x_words = b"".join(struct.pack("<H", x) for x, _ in mines)
        y_words = b"".join(struct.pack("<H", y) for _, y in mines)
        ids = bytes(32 * y + x for x, y in mines)
        mine_buffer = b"\x5a" + (ids if self.packed_board else x_words + y_words) + b"\xa5"
        # Every packed tile starts with state bits set to test that counting preserves them.
        initial = bytes([0x30] * 256) if self.packed_board else bytes(512)
        plane_end = plane + len(initial)
        ram, cycles = self.assembly(
            code, entry=entry, accumulator=len(mines), hl=parameters,
            memory=(
                (plane - 1, b"\x5a" + initial + b"\xa5"),
                (mine_list - 1, mine_buffer),
                (parameters, struct.pack("<HH", plane, mine_list)),
            ),
        )
        if ram[plane - 1] != 0x5a or ram[plane_end] != 0xa5:
            raise AssertionError("Adjacency wrote outside the count plane")
        if ram[mine_list - 1 : mine_list - 1 + len(mine_buffer)] != mine_buffer:
            raise AssertionError("Adjacency changed the input mine buffer")
        if self.packed_board:
            output = ram[plane:plane_end]
            if any(tile & 0xf0 != 0x30 for tile in output):
                raise AssertionError("Adjacency modified the packed state bits")
            return tuple(tile & 15 for tile in output), cycles
        return struct.unpack_from("<256H", ram, plane), cycles
