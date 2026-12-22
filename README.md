# TextSweeper

An implementation of Minesweeper for the TRS-80 Model 100 in BASIC with 8085 assembly subroutines for performance optimization.

[![Version](https://img.shields.io/badge/version-2.7.5-blue.svg)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-Freeware-green.svg)](LICENSE)

## Overview

TextSweeper brings the classic Minesweeper game to the TRS-80 Model 100 and compatible computers. The game features a 32×8 tile minefield displayed on the 40-column or 80-column screen, with optimized assembly routines for smooth gameplay on 1980s hardware.

## Features

- **Multiple difficulty levels**: Easy, Medium, Hard, Classic, and Custom (10-217 mines)
- **Chord reveal**: Click a satisfied tile to reveal all adjacent tiles automatically
- **Hardware optimization**: Assembly subroutines for mine generation and boundary calculations
- **Multi-platform support**: Works on Model 100, 102, 200, and DVI
- **Responsive controls**: WASD or arrow keys, with configurable flag placement

## Hardware Supported

- TRS-80 Model 100
- Tandy 102
- Tandy 200
- TRS-80 Disk/Video Interface (DVI)
- 40-column and 80-column display modes

## Controls

In the development build, the left eight columns hold game status and prompts. The 32×8 board starts in column 9. Press H to display controls over this area and H again to restore your game.

| Key | Action |
| --- | ------ |
| **WASD** / **Arrow Keys** | Move the cursor around the minefield |
| **F** | Set or unset flag on a tile |
| **Spacebar** / **Enter** | Reveal a tile, or chord reveal adjacent tiles |
| **H** | Toggle Help on all displays |
| **F8** | Exit to MENU |

## Difficulty Options

| Setting | Mines | Density |
| ------- | ----- | ------- |
| Easy | 30 | 11.72% |
| Medium | 46 | 17.97% |
| Hard | 52 | 20.31% |
| Classic | 36 | 14.06% |
| Custom | 10-217 | Variable |

## Repository Structure

### Source Code
- **`src/TSWEEP.DO`** - Fully commented source code with original formatting

### Distribution Files
- **`dist/ascii_packed/TSWEEP.DO`** - CI-generated compact ASCII ready for TELCOM
- **`dist/tokenized_packed/TSWEEP.BA`** - CI-generated tokenized binary for mComm/DeskLink

### Assembly Subroutines
Performance-critical routines written in 8085 assembly:

- **`CALC_BOUND.8085.ASM`** - Calculate adjacent tile boundaries
- **`PLACE_MINE.8085.ASM`** - Sample mines, update counts and locate mines for the loss display
- **`QUEUE_NEIGHBORS.8085.ASM`** - Track pending reveals with a four-byte group bitmap
- **`BOARD_ROW.8085.ASM`** - Format a row of packed tiles for BASIC to print

### Documentation
- **[Algorithm audit](docs/ALGORITHMS.md)** — Baseline algorithms, runtime bounds, and optimization proposals
- **`docs/VARIABLES.md`** - Comprehensive variable reference
- **`CHANGELOG.md`** - Version history and release notes
- **`LICENSE`** - Freeware license terms

### Tools
- **`tools/model100-basic-tools/`** - Git submodule with the legacy Python packer and tokenizer
- **`tools/hex_to_data.py`** - Converts assembled hex to BASIC DATA statements
- **`.github/workflows/release.yml`** - Release workflow that packages and attaches artifacts to GitHub Releases

### Build & Release
- Release artifacts are built via the shared GitHub release workflow on `v*` tags.
- The workflow attaches the `dist/` artifacts to the GitHub Release. The [development tools guide](tools/README.md) covers local builds and Model 100 regression tests.

## Installation

### For TELCOM (Serial Transfer)
1. Use `dist/ascii_packed/TSWEEP.DO` (from CI artifacts or Release downloads)
2. Transfer via serial connection
3. Load and run in BASIC

### For mComm/DeskLink (Direct File Transfer)
1. Use `dist/tokenized_packed/TSWEEP.BA` (from CI artifacts or Release downloads)
2. Copy directly to Model 100 filesystem
3. Run from MENU

## Development

### Assembly Integration
Assembly subroutines are stored as DATA statements in the BASIC code and loaded into memory at runtime. Use `tools/hex_to_data.py` to convert assembled machine code to decimal for embedding in BASIC.

### Memory Layout
- **Help overlay**: Rebuilds the upper-left 40×8 area from game state using a 32-character row buffer
- **Assembly routines**: Loaded dynamically into BASIC arrays
- **Game state**: `S%(127)` stores one byte per tile, with flags and the adjacent mine count

See [docs/VARIABLES.md](docs/VARIABLES.md) for complete memory and variable documentation.

## Performance

Version 2.7.4 includes optimizations:
- String conversion optimization (~3% improvement in flood-fill)
- Assembly boundary calculation
- Stack-based flood-fill using ALTLCD buffer

## Version History

See [CHANGELOG.md](CHANGELOG.md) for detailed version history.

**Latest published release** · 2.7.5 (December 2025)

The title screen shows the version of the build you are running. The development version is set in [the BASIC source](src/TSWEEP.DO).

## License

Copyright © 2017-2025 George M. Rimakis. All rights reserved.

This software is provided as **freeware** for personal, non-commercial use. You may use, copy, and distribute the unmodified software freely. Modifications are permitted for personal use only. See [LICENSE](LICENSE) for full terms.

## Author

Created by George M. Rimakis

---

*TextSweeper - Bringing classic puzzle gaming to vintage portable computers since 2017*
