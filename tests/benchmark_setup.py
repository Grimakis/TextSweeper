#!/usr/bin/env python3
"""Compare setup, reveal and loss cycles."""

import argparse
import re
import statistics
import subprocess
from pathlib import Path

from check_model100 import START, move, parse_snapshots, verify_board

CLOCKS = (0, 1, 3599, 3600, 45296, 86399)


def measure_opening(runner, rom, listing, seconds, selection):
    # The first-reveal handler branches past setup if the mines already exist.
    match = re.search(r"(?im)^(\d+)\s+[^\n]*?\bIF\s*M\s*=\s*1\s*THEN\s*(\d+)",
                      listing.read_text())
    if not match:
        raise ValueError(f"Cannot find the setup and reveal lines in {listing}")
    artifact = listing.with_suffix(".BA")
    result = subprocess.run(
        [runner, "--measure", *match.groups(), rom, artifact, str(seconds), "", selection, " "],
        capture_output=True, text=True, timeout=20,
    )
    if result.returncode:
        raise RuntimeError(f"{artifact}: {result.stderr}")
    title, ready, snapshot = parse_snapshots(result.stdout)
    timing, mine_order = result.stderr.splitlines()
    startup, setup, reveal = map(int, timing.split())
    phases = (startup, ready.cycles - title.cycles, setup, reveal)
    return snapshot, bytes.fromhex(mine_order), phases, snapshot.cycles - ready.cycles


def measure(runner, rom, listing, seconds, selection):
    return measure_opening(runner, rom, listing, seconds, selection)[:3]


def measure_loss(runner, rom, listing, seconds, selection, opened):
    target = min(opened.mines, key=lambda tile: len(move(START, tile)))
    result = subprocess.run(
        [runner, rom, listing.with_suffix(".BA"), str(seconds),
         selection + " " + move(START, target), " "],
        capture_output=True, text=True, check=True, timeout=20,
    )
    before, lost = parse_snapshots(result.stdout)
    if before.board != opened.board or b"LOSE!" not in lost.screen:
        raise RuntimeError(f"Replay or loss failed for {listing} at {seconds}")
    offset = 8 if opened.screen.startswith(b"    TEXT") else 0
    if any(lost.screen[40 * y + offset + x] != ord("*") for x, y in opened.mines):
        raise RuntimeError(f"Missing mine on loss for {listing} at {seconds}")
    return lost.cycles - before.cycles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("rom", type=Path)
    parser.add_argument("baseline", type=Path, help="baseline packed .DO with matching .BA")
    parser.add_argument("candidate", type=Path, help="candidate packed .DO with matching .BA")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--move-pane", action="store_true",
                      help="Compare a right-pane baseline to a left-pane candidate")
    mode.add_argument("--different-layouts", action="store_true",
                        help="Validate each layout independently and time loss on each board")
    args = parser.parse_args()
    losses = []
    samples = []
    memory = []
    print("case     clock   old setup   new setup   old reveal   new reveal" + ("    old loss    new loss" if args.different_layouts else ""))
    configurations = [(f" {preset}", str(preset), clock)
                      for preset in range(1, 5) for clock in CLOCKS]
    configurations += [(" 510\r", "10", 3600), (" 5217\r", "217", 3600)]
    for selection, name, seconds in configurations:
        old, old_mines, old_cycles = measure(
            args.runner.resolve(), args.rom, args.baseline, seconds, selection
        )
        new, new_mines, new_cycles = measure(
            args.runner.resolve(), args.rom, args.candidate, seconds, selection
        )
        loss_text = ""
        expected_screen = old.screen
        if args.move_pane:
            expected_screen = b"".join(old.screen[i+32:i+40] + old.screen[i:i+32]
                                       for i in range(0, 320, 40))
        if args.different_layouts:
            count = {"1": 30, "2": 46, "3": 52, "4": 36}.get(name, int(name))
            for snapshot in (old, new):
                verify_board(snapshot, START, count)
            pair = tuple(measure_loss(args.runner.resolve(), args.rom, listing, seconds, selection, snapshot)
                         for listing, snapshot in ((args.baseline, old), (args.candidate, new)))
            losses.append(pair)
            loss_text = f"  {pair[0]:>10,}  {pair[1]:>10,}"
        elif old.board != new.board or expected_screen != new.screen or old_mines != new_mines:
            raise RuntimeError(f"Board, mine order or display differs for case {name}, clock {seconds}")
        samples.append((old_cycles, new_cycles))
        memory.append((len(old.mines), old, new))
        print(f"{name:>4}    {seconds:05d}   {old_cycles[2]:>9,}   {new_cycles[2]:>9,}"
              f"   {old_cycles[3]:>10,}   {new_cycles[3]:>10,}{loss_text}")

    print("\nMedian paired cycle change")
    for index, label in enumerate(("Title startup", "Board preparation", "First-click setup", "Reveal")):
        changes = [(new[index] - old[index]) / old[index] for old, new in samples]
        print(f"{label:>17} {statistics.median(changes):+.1%}")
    if losses:
        print(f"{'Loss':>17} {statistics.median(new / old - 1 for old, new in losses):+.1%}")
        print("Reveal and whole-click timings include different flood sizes.")
    first_click_changes = [(sum(new[2:]) - sum(old[2:])) / sum(old[2:]) for old, new in samples]
    print(f"{'Whole first click':>17} {statistics.median(first_click_changes):+.1%}"
          f" (range {min(first_click_changes):+.1%} to {max(first_click_changes):+.1%})")
    print("\nResident bytes at the first post-reveal keyboard poll")
    print(" Mines     Board payload      Board + pool + mine list      BASIC program + variables + arrays")
    for count in sorted({count for count, _, _ in memory}):
        _, old, new = next(item for item in memory if item[0] == count)
        reduction = 1 - new.board_array_bytes / old.board_array_bytes
        print(f"{count:>6}     {old.board_bytes:>5,} → {new.board_bytes:<5,}"
              f"         {old.board_array_bytes:>5,} → {new.board_array_bytes:<5,} ({reduction:.1%} less)"
              f"         {old.resident_basic_bytes:>6,} → {new.resident_basic_bytes:<6,}")
    reductions = [1 - new.board_array_bytes / old.board_array_bytes for _, old, new in memory]
    print(f"Smallest board-array reduction across all {len(memory)} cases: {min(reductions):.1%}")
    for listing in (args.baseline, args.candidate):
        artifact = listing.with_suffix(".BA")
        print(f"{artifact}: {artifact.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
