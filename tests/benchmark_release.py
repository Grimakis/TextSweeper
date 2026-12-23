"""Compare published 2.7.5 with a packed left-sidebar build on the 32x8 LCD."""
import argparse
import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from benchmark_setup import CLOCKS, measure_loss, measure_opening
from check_model100 import START, WIDTH, neighbors, verify_board


def check_flood(snapshot, offset):
    pending, seen = {START}, set()
    while pending:
        x, y = pending.pop()
        seen.add((x, y))
        if not snapshot.field(x, y, 2):
            pending.update(neighbors(x, y) - seen)
    for i, state in enumerate(snapshot.board[:256]):
        y, x = divmod(i, WIDTH)
        assert (state == 2) == ((x, y) in seen)
        count = snapshot.field(x, y, 2)
        glyph = (48 + count if count else 32) if state == 2 else 239
        assert snapshot.screen[40*y + x + offset] == glyph
    return len(seen)


def sample(args, case):
    group, name, count, seconds, keys = case
    for listing, offset in ((args.baseline, 0), (args.candidate, 8)):
        inputs = (args.runner.resolve(), args.rom, listing, seconds, keys)
        board, _, phases, click = measure_opening(*inputs)
        verify_board(board, START, count, clock_reads=3 if offset == 0 else 1)
        opened = check_flood(board, offset)
        startup, prep, setup, reveal = phases
        loss = measure_loss(*inputs, board) if group == 'standard' else ''
        yield (group, name, count, seconds, 'candidate' if offset else 'v2.7.5',
               startup, prep, setup, reveal, opened, click, startup+prep+click, loss,
               board.board_bytes, board.board_array_bytes, board.resident_basic_bytes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('runner', 'rom', 'baseline', 'candidate'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--extended', action='store_true', help='Add 24 distinct minute/second pairs per preset')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Board validation requires Python without -O')
    presets = [('Easy', 30), ('Medium', 46), ('Hard', 52), ('Classic', 36)]
    cases = [('standard', name, n, t, f' {i}') for i, (name, n) in enumerate(presets, 1)
             for t in CLOCKS]
    cases += [('standard', 'Custom', n, 3600, f' 5{n}\r') for n in (10, 217)]
    if args.extended:
        cases += [('crossover', 'Custom', n, 3600, f' 5{n}\r') for n in (100, 101)]
        cases += [('extended', name, n, (i*3673 + 23) % 86400, f' {key}')
                  for key, (name, n) in enumerate(presets, 1) for i in range(24)]
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(('suite', 'difficulty', 'mines', 'seconds', 'build', 'startup', 'prep',
                     'setup', 'reveal', 'opened', 'click', 'run_to_open', 'loss',
                     'board_payload', 'board_arrays', 'resident'))
    with ThreadPoolExecutor(4) as pool:
        for rows in pool.map(lambda case: list(sample(args, case)), cases):
            writer.writerows(rows)


if __name__ == '__main__':
    main()
