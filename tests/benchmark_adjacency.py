#!/usr/bin/env python3
"""Compare the 8085 adjacency routines directly on identical mine lists."""

import argparse
import random
import statistics
from pathlib import Path

from algorithm_harness import AlgorithmHarness
from benchmark_setup import CLOCKS
from check_model100 import HEIGHT, START, WIDTH, neighbors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("rom", type=Path)
    parser.add_argument("baseline", type=Path, help="baseline numbered BASIC source")
    parser.add_argument("candidate", type=Path, help="candidate numbered BASIC source")
    args = parser.parse_args()

    baseline = AlgorithmHarness(args.runner, args.rom, args.baseline)
    candidate = AlgorithmHarness(args.runner, args.rom, args.candidate)
    if baseline.floyd or candidate.floyd:
        print("Floyd timings include placement and the per-draw test driver. "
              "Legacy timings cover only adjacency.")
    eligible = sorted(
        {(x, y) for y in range(HEIGHT) for x in range(WIDTH)} - neighbors(*START)
    )
    cases = [(str(count), seed, random.Random(seed).sample(eligible, count))
             for count in (10, 30, 46, 52, 36, 217) for seed in CLOCKS]
    cases += [("corner", "-", [(0, 0)]), ("edge", "-", [(16, 0)]),
              ("interior", "-", [START])]

    changes = []
    print("    case    seed    old cycles    new cycles     change")
    for name, seed, mines in cases:
        old_counts, old_cycles = baseline.adjacency(mines)
        new_counts, new_cycles = candidate.adjacency(mines)
        if old_counts != new_counts:
            raise RuntimeError(f"Adjacency plane differs for case {name}, seed {seed}")
        change = (new_cycles - old_cycles) / old_cycles
        if len(mines) > 1:
            changes.append(change)
        print(f"{name:>8} {seed:>7} {old_cycles:>13,} {new_cycles:>13,} {change:>+9.1%}")
    print(f"Median paired change across {len(changes)} boards: {statistics.median(changes):+.1%}")


if __name__ == "__main__":
    main()
