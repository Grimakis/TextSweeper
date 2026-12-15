"""Run isolated production BASIC lines and embedded 8085 DATA in the ROM runner."""

import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from check_model100 import parse_snapshots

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
        return result.stdout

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
            snapshot, = parse_snapshots(self.run(self.rom, listing, str(clock), keys).decode())
        marker = snapshot.screen[32:39]
        if marker.startswith(b"FAIL"):
            expression = checks[int(marker[4:7])]
            raise AssertionError(f"BASIC expression failed: {expression}")
        if not marker.startswith(b"PASS"):
            raise AssertionError("BASIC routine did not reach the fixture assertions")
        return snapshot

    def machine_code(self, line):
        statement = self.lines[line].split(":", 1)[0]
        if not statement.startswith("DATA "):
            raise ValueError(f"Expected a DATA statement at BASIC line {line}")
        return bytearray(int(token) for token in statement[5:].split(","))

    def assembly(self, code, *, entry=0xa000, accumulator=0, hl=0, memory=(), lcd=False):
        with TemporaryDirectory() as folder:
            patches = Path(folder) / "patches.bin"
            patches.write_bytes(b"".join(
                struct.pack("<HH", address, len(data)) + data
                for address, data in ((entry, code), *memory)
            ))
            args = ("--lcd",) if lcd else ()
            ram = self.run(
                "--call", self.rom, patches, hex(entry), str(accumulator), hex(hl), *args
            )
        if len(ram) != 0x8000:
            raise AssertionError(f"Expected 32 KiB of RAM, received {len(ram)} bytes")
        return bytes(0x8000) + ram
