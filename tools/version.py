#!/usr/bin/env python3
"""Manage the version displayed by BASIC and used in release artifacts."""

import argparse
from dataclasses import dataclass
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "src/TSWEEP.DO"
VERSION = re.compile(
    rb'^1 CLEAR:VE\$="(?P<version>([0-9]+)\.([0-9]+)\.([0-9]+)(?:-dev\.([1-9][0-9]*))?)":CLS\r?$'
)


@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    dev: int = 0

    def __str__(self):
        suffix = f"-dev.{self.dev}" if self.dev else ""
        return f"{self.major}.{self.minor}.{self.patch}{suffix}"

    def order(self):
        # A release sorts after every development build of the same patch.
        return self.major, self.minor, self.patch, self.dev == 0, self.dev

    def next_build(self):
        if self.dev:
            return Version(self.major, self.minor, self.patch, self.dev + 1)
        return Version(self.major, self.minor, self.patch + 1, 1)


def version_match(source):
    match = VERSION.match(source.partition(b"\n")[0])
    if match is None:
        raise ValueError(f"Expected VE$ in X.Y.Z or X.Y.Z-dev.N format on line 1 of {SOURCE}")
    return match


def version_of(source):
    _, major, minor, patch, dev = version_match(source).groups()
    return Version(int(major), int(minor), int(patch), int(dev or 0))


def git_source(revision):
    return subprocess.check_output(
        ["git", "show", f"{revision}:{SOURCE}"], cwd=ROOT,
    )


def bump():
    path = ROOT / SOURCE
    source = path.read_bytes()
    committed = version_of(git_source("HEAD"))
    current = version_of(source)
    if current.order() < committed.order():
        raise ValueError(f"The working version is older than HEAD in {SOURCE}")
    if current.order() > committed.order():
        print(f"{current} is already set for the next commit.")
        return
    updated = current.next_build()
    start, end = version_match(source).span("version")
    path.write_bytes(source[:start] + str(updated).encode() + source[end:])
    print(f"Set {SOURCE} to {updated}. Stage the version change with the commit.")


def check_staged():
    committed = version_of(git_source("HEAD"))
    staged = version_of(git_source(""))
    if staged.order() <= committed.order():
        raise ValueError(
            f"Staged TextSweeper version {staged} must exceed "
            f"HEAD's {committed}. "
            "Run python3 tools/version.py bump and stage the VE$ change."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("show", "bump", "check-staged"))
    args = parser.parse_args()
    try:
        if args.command == "show":
            print(version_of((ROOT / SOURCE).read_bytes()))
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
