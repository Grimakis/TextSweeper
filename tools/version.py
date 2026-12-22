#!/usr/bin/env python3
"""Manage the version displayed by BASIC and used in release artifacts."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "src/TSWEEP.DO"
VERSION = re.compile(rb'^1 CLEAR:VE\$="([0-9]+)\.([0-9]+)\.([0-9]+)":CLS\r?$', re.M)


def version_match(source):
    match = VERSION.search(source)
    if match is None:
        raise ValueError(f"Expected a numeric VE$ version on line 1 of {SOURCE}")
    return match


def version_of(source):
    return tuple(map(int, version_match(source).groups()))


def format_version(version):
    return ".".join(map(str, version))


def git_source(revision):
    return subprocess.check_output(
        ["git", "show", f"{revision}:{SOURCE}"], cwd=ROOT,
    )


def next_patch(version):
    major, minor, patch = version
    return major, minor, patch + 1


def bump():
    path = ROOT / SOURCE
    source = path.read_bytes()
    committed = version_of(git_source("HEAD"))
    match = version_match(source)
    current = tuple(map(int, match.groups()))
    if current < committed:
        raise ValueError(f"The working version is older than HEAD in {SOURCE}")
    if current > committed:
        print(f"{format_version(current)} is already set for the next commit.")
        return
    updated = format_version(next_patch(committed))
    path.write_bytes(source[:match.start(1)] + updated.encode() + source[match.end(3):])
    print(f"Set {SOURCE} to {updated}. Stage the version change with the commit.")


def check_staged():
    committed = version_of(git_source("HEAD"))
    staged = version_of(git_source(""))
    if staged <= committed:
        raise ValueError(
            f"Staged TextSweeper version {format_version(staged)} must exceed "
            f"HEAD's {format_version(committed)}. "
            "Run python3 tools/version.py bump and stage the VE$ change."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("show", "bump", "check-staged"))
    args = parser.parse_args()
    try:
        if args.command == "show":
            print(format_version(version_of((ROOT / SOURCE).read_bytes())))
        elif args.command == "bump":
            bump()
        else:
            check_staged()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"TextSweeper version: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
