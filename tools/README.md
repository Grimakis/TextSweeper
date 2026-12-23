# TextSweeper Development Tools

Tools for packing and tokenizing BASIC code for TRS-80 Model 100/102 and Tandy 200 computers.

## Version commits and test builds

Set up the version check once per checkout with `git config --local core.hooksPath .githooks`. Run `python3 tools/version.py bump` before each commit, including test-only and documentation commits. After a stable version such as `2.7.8`, the first bump sets `2.7.9-dev.1` in `src/TSWEEP.DO`. Later bumps advance the number within the current prerelease stage. Repeating the command before committing keeps the same version. Stage the `VE$` edit with the other changes. The hook checks the staged value against `HEAD`.

To target a new minor or major version, set `VE$` to a higher development version such as `3.0.0-dev.1`. To start alpha testing, change the suffix to `-alpha.1`. The version check orders dev builds before alpha builds and alpha builds before the stable release. For a stable release, remove the prerelease suffix explicitly and commit that change. Reserve `v*` tags for publishing releases.

Run `python3 tools/version.py show` to read the working version. Both build formats use that value on the title screen. For a test build of the next commit, bump before packing. Repeat builds of the same commit keep its version. Publishing still requires a release tag.

## Build the release artifacts locally

The alpha files use a local build of `@m100/cli@0.16.0` with variable minification enabled. Alpha tags publish the tested files under `releases/<tag>/` after checking the source version and checksums. The stable build uses the shared workflow. Run the same build steps from the repository root with a Node.js 20 installation. The tokenized Model 100 artifact uses base address `8001`.

```sh
work=$(mktemp -d)
m100() {
  if [ -n "${TEXTSWEEPER_LOCAL_CLI:-}" ]; then
    node "$TEXTSWEEPER_LOCAL_CLI" "$@"
  else
    npm exec --yes --package="@m100/cli@${TEXTSWEEPER_CLI_VERSION:-0.16.0}" -- m100 "$@"
  fi
}
source_file=src/TSWEEP.DO

m100 lint "$source_file"
m100 squash "$source_file" --out "$work/squash.DO"
compact="$work/squash.DO"
if [ "${TEXTSWEEPER_MINIFY_VARS:-true}" = true ]; then
  m100 minify-vars "$compact" --out "$work/minified.DO"
  compact="$work/minified.DO"
fi
m100 renumber "$compact" --start 1 --increment 1 --out "$work/renumber.DO"
m100 pack "$work/renumber.DO" --out "$work/pack.DO"
m100 renumber "$work/pack.DO" --start 1 --increment 1 --out "$work/TSWEEP.DO"
m100 lint "$work/TSWEEP.DO"
m100 tokenize "$work/TSWEEP.DO" --out "$work/TSWEEP.BA" --base 8001
```

To use an unpublished local build, run `npm ci && npm run build` in the sibling `VSC-M100-BASIC` repository. Back in TextSweeper, set `export TEXTSWEEPER_LOCAL_CLI=../VSC-M100-BASIC/packages/cli/dist/main.js` before running the commands above.

To reproduce v2.7.5, unset `TEXTSWEEPER_LOCAL_CLI`, export `TEXTSWEEPER_CLI_VERSION=0.9.7 TEXTSWEEPER_MINIFY_VARS=false` and build the source from that tag with the same commands. The published `TSWEEP.DO` and `TSWEEP.BA` match SHA-256 hashes `2b6630837b012276a510dd1f6b527a57ba6c8845b690c279c711143e658b21cd` and `5aa1df2103eab293b31daa5ee362d54872535523b408f61674fe62a3bc52e6e2`, respectively. The stable workflow pins the reusable workflow to a commit. [Published v2.7.5 release](https://github.com/Grimakis/TextSweeper/releases/tag/v2.7.5)

For direct RAM import in `rust-m100-core`, append the two-byte end-of-program link once to a fresh `.BA` from CLI 0.16.0. The tokenizer writes the last line's terminating byte and leaves out the zero link it points to.

```sh
printf '\000\000' >> "$work/TSWEEP.BA"
```

## Run Model 100 regression tests

Use VirtualT revision `8cea0d1` and a 32 KiB Model 100 ROM image. The fixtures were verified with `M100rom.bin` SHA-256 `b09d6363c6dd01d785e9ae113d38c65f81e41023e6d1fbb6cb3cbd034e39bec3`. Set `virtualt` to the checkout path and `rom` to the ROM image path. Run from the repository root after building the artifacts above. [VirtualT source](https://github.com/Grimakis/VirtualT/tree/8cea0d1f12d8ec5f658574ad382966525ec00750)

```sh
cc -O2 -fsigned-char -I "$virtualt/src" tests/model100_rom.c \
  "$virtualt/src/doins.c" -o "$work/model100-rom"
python3 tests/check_model100.py "$work/model100-rom" "$rom" \
  "$work/TSWEEP.DO" "$work/TSWEEP.BA"
python3 -B -m unittest discover -s tests
```

The runner enters the packed `.DO` through the ROM's BASIC line editor and loads the `.BA` in BASIC memory. It injects a clock and keyboard events and reads the screen and board from memory. The printed first-reveal cycle totals span the reveal keypress through the next keyboard poll and include mine placement, adjacency counting, and rendering. The six clock inputs, in seconds after midnight, are 0, 1, 3599, 3600, 45296, and 86399.

### Run the algorithm unit tests

Use Python 3.11 or later and the same compiled ROM runner. This suite runs from the numbered BASIC source and needs no packed build.

```sh
python3 -B tests/check_algorithms.py "$work/model100-rom" "$rom" -v
```

The [BASIC fixture definitions](../tests/algorithm_fixtures.toml) select inclusive source-line ranges and specify the input state and expected result. `entry` names the routine's first line. `return_after` adds a `RETURN` to the temporary program for routines that normally fall through. The [Python tests](../tests/check_algorithms.py) also use exit-line stubs to observe where gameplay branches go. Use `--source path/to/TSWEEP.DO` to run the same tests on another revision.

The BASIC cases cover the clock seed, mine placement, adjacency, reveal and flood fill, chording, the flag toggle, cursor bounds, difficulty selection, victory and loss, confirmation input, and sidebar and bottom-row redraws. The assembly cases execute the embedded `DATA` routines. They check every board coordinate, the adjacency plane and its buffer guards, the selector's eligible ranks and packed writes, row formatting and its buffer guards, all 256 possible decoded byte values, and jump operands that cross a memory page. The extended-display test projects 40- and 80-column BASIC print positions onto the Model 100 LCD and checks Help restoration. The allocation test uses the runner’s `--arrays` option to read the complete packed board and neighbor array. It substitutes model and display bytes, selects all six geometries through the production menu, projects visible output onto the 40×8 LCD and checks the complete flood against an independent traversal. The difficulty cases compare all 24 preset selections with actual mine counts, exercise the custom endpoints on each board and check rejection just beyond each limit. A sparse board may win on the first click. The test verifies that all safe tiles were reached before accepting the win prompt. Native Tandy 200 and DVI testing remains separate.

### Run the platform matrix

Use a local rust-m100-core workspace with the DVI emulator, Rust 2024 and Python 3. Set `core` to that workspace, `roms` to a directory containing the original US ROM images named `TRS-80_Model_100.orig.bin`, `TANDY_Model_102.us.orig.bin` and `Tandy_200.us.orig.bin`, and `dvi` to a directory containing `m40.rom`, `m17.rom` and `DVI.DAT`. The keyboard hooks and BASIC pointers depend on these ROMs. Use the RAM-ready build above with its final zero link.

```sh
cargo build --manifest-path "$core/Cargo.toml" --target-dir "$work/target" -p model100-core --release
rustc --edition 2024 -O -L dependency="$work/target/release/deps" \
  --extern model100_core="$work/target/release/libmodel100_core.rlib" \
  tests/rom_matrix.rs -o "$work/rom-matrix"
python3 -B tests/benchmark_platforms.py "$work/rom-matrix" "$roms" "$dvi" \
  "$work/TSWEEP.BA" > "$work/platform.csv"
```

The probe boots each ROM, selects the display through BASIC, rebases the program links and runs the game. It reads LCD RAM or the DVI controller text buffer. Each CSV row covers one model, starting display and size. A complete run produces 40 data rows. The four LCD cases are joined by six sizes on each of three DVI hosts starting in both widths. The driver checks 40-column setup, the width selected for play, and restoration on replay, declining replay and confirmed F8 exit. See [Step 8](../TextSweeper-Development-Plan.md#step-8-platform-validation) for the timing and memory definitions.

### Benchmark first-click setup

Build both revisions with the pinned CLI. Keep each packed `.DO` beside its matching `.BA`. The listing provides the setup and reveal line numbers for the tokenized program.

```sh
python3 -B tests/benchmark_setup.py "$work/model100-rom" "$rom" \
  "$baseline_dir/TSWEEP.DO" "$candidate_dir/TSWEEP.DO"
```

The benchmark runs all four presets at six clock values plus custom boards with 10 and 217 mines. By default it checks the full board, mine order when available, and display. Use `--move-pane` against `0e23aba` to rotate each baseline row by eight columns before comparing all screen bytes. For the Floyd comparison against `2832038`, append `--different-layouts`. This validates each board independently and replays each opening to time a mine hit through the replay prompt. Different openings can reveal different numbers of tiles, so compare setup separately. Setup runs from the reveal handler's entry until it reaches the first reveal line. Reveal runs from that line until the game polls the keyboard again. Board preparation covers difficulty selection through the initial board display.

For the packed-board comparison, build commit `69fd19c` as the baseline and use the same newly compiled ROM runner for both builds. The memory report reads the board payload, the BASIC array records for the board and mine generation, and the resident span from the start of the program to the end of the arrays at the first post-reveal keyboard poll.

To isolate the 8085 routine, pass the two numbered BASIC source listings to the direct-call benchmark. It compares the complete count plane for each fixed mine list and times execution from entry through `RET`. The BASIC loader and jump relocation occur outside the measured call.

```sh
python3 -B tests/benchmark_adjacency.py "$work/model100-rom" "$rom" \
  "$baseline_dir/source.DO" src/TSWEEP.DO
```

For Floyd builds this direct-call timing includes the per-draw test driver, selection and counting. Use the setup benchmark for comparisons to older builds with standalone counting.

Assemble [PLACE_MINE](../assembly_subroutines/PLACE_MINE.8085.ASM) at address zero with ASM80 1.11.14 in `I8080` mode. The first 243 bytes match BASIC lines 52000–52002. The next 39 bytes match the relocation table at line 52003. For [QUEUE_NEIGHBORS](../assembly_subroutines/QUEUE_NEIGHBORS.8085.ASM), lines 52400–52403 hold 349 bytes including padding and line 52404 holds its 37-byte table. The last jump target, `process`, is at offset 255. Keep all relocated targets and operands within offsets 0–255. The straight-line tile processor can extend past that boundary. The board IDs and ranks are 16-bit values.

### Embed machine code in BASIC

Run `python3 tools/sixbit.py` with whitespace-separated hex bytes on standard input. Encode each code section and its relocation table separately. Preserve one READ per emitted string and update the call counts if the number of chunks changes. Keep the quoted strings intact, including punctuation and lowercase letters.

Each group stores the top two bits of up to three bytes in one header, followed by each byte’s low six bits. Add 35 to each six-bit value to obtain a printable character from `#` through `b`. A partial group comes first, so the 8085 starts a new group whenever the remaining character count is divisible by four. The [decoder](../assembly_subroutines/DECODE_SIXBIT.8085.ASM) itself uses 44 decimal bytes at line 56500. Line 56510 patches its two loops once, after allocating the loader scalars.

Line 56200 passes the string descriptor to the decoder and advances the destination by `LEN(TM$)*3\4` bytes. Placement, reveal and row formatting each carry a table at an odd offset after their instructions. The 34-byte [relocator](../assembly_subroutines/RELOCATE.8085.ASM) at line 52500 reads the table at byte offset `2*A+1`. Each pair gives the offset of a jump operand followed by the offset of its target, relative to the code entry. A zero operand offset ends the table. Use A=121 for placement (lines 4040 and 12000), 174 for reveal (5000) and 25 for row formatting (18000). Update these values and array sizes if code lengths change.

## Legacy Python build

The `tools/model100-basic-tools` Git submodule supplies the Python packer and tokenizer described below.

### Complete workflow

```
Source Code (.BASIC)
    ↓
model100-basic-tools/src/pack_basic.py      ← Remove comments, merge lines, optimize
    ↓
Packed ASCII (.DO)
    ↓
model100-basic-tools/src/tokenize_basic.py  ← Convert to binary token format
    ↓
Tokenized Binary (.BA) ← Ready for Tandy!
```

## pack_basic.py

Python-based BASIC code packer that removes comments, strips whitespace, merges lines, and renumbers for maximum compression. Replaces the need for ROM2/Cleuseau running in a Tandy emulator.

### Features

- **Comment removal**: Strips all comment lines and inline comments
- **Space optimization**: Removes unnecessary spaces (preserves required spaces before AND/OR)
- **Line merging**: Combines non-target lines to reduce line count
- **Smart renumbering**: Renumbers to sequential 1, 2, 3... (saves bytes in tokenized format)
- **Line length enforcement**: Respects 255-character limit for TRS-80 Model 100
- **Reference updating**: Automatically updates all GOTO/GOSUB/THEN/ELSE line number references

### Usage

```bash
python model100-basic-tools/src/pack_basic.py src/TSWEEP.DO ascii_packed/TSWEEP.DO
```

### Example Output

```
Parsed 144 non-comment lines
Found 41 line number targets
Merged into 56 lines

Line number range: 1-54010 -> 1-56
Line number bytes saved: 647 -> 103 (544 bytes)

Packed: src/TSWEEP.DO -> ascii_packed/TSWEEP.DO
```

### How It Works

1. **Parse**: Reads source file, removes comment-only lines
2. **Find targets**: Identifies all line numbers referenced by GOTO/GOSUB/THEN/ELSE
3. **Pack**: Removes comments and excess spaces from each line
4. **Merge**: Combines consecutive non-target lines with `:` separator
5. **Length check**: Splits lines exceeding 255 characters
6. **Renumber**: Assigns sequential line numbers starting from 1
7. **Update references**: Updates all GOTO/GOSUB/THEN/ELSE to new line numbers

### Notes

- Target lines (referenced by GOTO/GOSUB) cannot be merged
- Lines are merged until they reach ~250 characters (leaving headroom for line number)
- More aggressive than ROM2/Cleuseau (better compression)
- Preserves spaces before AND/OR keywords for BASIC parser compatibility

---

## hex_to_data.py

Converts assembled 8085 machine code (in hexadecimal format) to BASIC DATA statements for embedding in TextSweeper.

### Usage

```bash
# From hex string
python hex_to_data.py "21 C0 FC 01 40 01 7E"

# From file
python hex_to_data.py < assembled_output.hex

# Direct paste
python hex_to_data.py "
    21 C0 FC    ; LXI H, FCC0H
    01 40 01    ; LXI B, 320D
    7E          ; MOV A,M
"
```

### Output

```
DATA 33,192,252,1,64,1,126
Bytes: 7
```

The DATA statement can be copied directly into the BASIC source code.

### Assembly Workflow

1. **Write assembly code** in `.ASM` file (e.g., `CALC_BOUND.8085.ASM`)

2. **Assemble using external tool**:
   - Use an 8085 assembler (ASM80, GNUSim8085, etc.)
   - Output hex or list file with machine code

3. **Copy hex bytes** from assembler output

4. **Convert to DATA statement**:
   ```bash
   python hex_to_data.py "21 C0 FC ..."
   ```

5. **Paste into BASIC**:
   ```basic
   50000 DATA 33,192,252,1,64,1,126,205,68,75,35,11,120,177,194,5,247,201
   ```

6. **Update DIM and POKE statements** in BASIC to load the machine code

### Example: Adding a New Assembly Routine

Say you write a new routine `FAST_COPY.8085.ASM`:

```assembly
    LXI H, FE00H    ; Source
    LXI D, FCC0H    ; Dest
    LXI B, 320D     ; Count
LO: MOV A,M
    STAX D
    INX H
    INX D
    DCX B
    MOV A,B
    ORA C
    JNZ LO
    RET
```

Assemble it and get hex output:
```
21 00 FE 11 C0 FC 01 40 01 7E 12 23 13 0B 78 B1 C2 0A 00 C9
```

Convert to DATA:
```bash
$ python hex_to_data.py "21 00 FE 11 C0 FC 01 40 01 7E 12 23 13 0B 78 B1 C2 0A 00 C9"
DATA 33,0,254,17,192,252,1,64,1,126,18,35,19,11,120,177,194,10,0,201
Bytes: 20
```

Add to BASIC:
```basic
55000 DATA 33,0,254,17,192,252,1,64,1,126,18,35,19,11,120,177,194,10,0,201
55010 DIM FC%(10):FOR N=0 TO 19:READ A%:POKE VARPTR(FC%(0))+N,A%:NEXT:RETURN
```

Then call it:
```basic
CALL VARPTR(FC%(0))
```

## Notes

- A semicolon starts a comment that runs to the end of the line
- Hex bytes can be separated by spaces, tabs, or newlines
- Each token must contain one or two hex digits
- Input is case-insensitive
- Labels and symbolic references must be resolved before conversion (done by the assembler)

---

## tokenize_basic.py

Converts packed ASCII BASIC to tokenized binary format compatible with TRS-80 Model 100, Tandy 102, and Tandy 200 computers.

### Features

- **Complete token table**: 128 keywords + operators + functions (0x80-0xFF)
- **Proper binary format**: [PL PH][LL LH][code][0x00] structure
- **Line pointer calculation**: Correct address computation for jump targets
- **Special case handling**: ELSE token always preceded by colon, single quotes expand properly
- **Byte-for-byte compatibility**: Produces code identical to original Tandy tokenizer

### Usage

```bash
# Model 100/102 (base 0x8001)
python model100-basic-tools/src/tokenize_basic.py input.DO output.BA 0x8001

# Tandy 200 (base 0xA001)
python model100-basic-tools/src/tokenize_basic.py input.DO output.BA 0xA001

# Default (Model 100/102)
python model100-basic-tools/src/tokenize_basic.py input.DO output.BA
```

### How It Works

1. **Parse**: Reads ASCII BASIC line by line
2. **Tokenize**: Converts keywords to single-byte tokens
3. **Special cases**: Handles ELSE (add colon) and quotes (expand)
4. **Structure**: Writes binary format with line headers and terminators
5. **Pointers**: Calculates next-line addresses for all lines

### Token Table

| Range | Type | Examples |
|-------|------|----------|
| 0x80-0x8F | Control Flow | END, FOR, NEXT, GOTO, IF, RETURN, REM, STOP |
| 0x90-0xBF | I/O & Commands | PRINT, INPUT, POKE, CALL, CLS, LOAD, SAVE |
| 0xC0-0xCF | Operators | TO, THEN, AND, OR, NOT, STEP |
| 0xD0-0xDF | Math | +, -, *, /, ^, >, =, <, MOD |
| 0xE0-0xEF | Functions | INT, ABS, SQR, RND, SIN, COS, LOG, EXP, PEEK |
| 0xF0-0xFF | String Funcs | LEN, STR$, VAL, ASC, CHR$, LEFT$, MID$, RIGHT$ |

### Special Cases

- **Single Quote** `'` → `0x3A 0x8E 0xFF` (colon + REM + quote token)
- **ELSE Token** → Always preceded by `0x3A` (colon) if not present
- **Double Quotes** `"` → Preserved as ASCII `0x22`

### Binary File Format

Each tokenized line:
```
Bytes 0-1:   PL PH     (Next line address, little-endian)
Bytes 2-3:   LL LH     (Line number, little-endian)
Bytes 4-N:   Code      (Tokenized BASIC keywords and ASCII)
Byte N+1:    0x00      (Line terminator)
```

### Example

Converting: `CLEAR:VE$="2.7.4"`

```
Source:  CLEAR:VE$="2.7.4"
Tokens:  0xA7  0x3A  ...
Result:  A7 3A (CLEAR keyword + colon)
```

### Platform Support

| Platform | Base Address | Status |
|----------|--------------|--------|
| Model 100 | 0x8001 | ✓ Tested |
| Tandy 102 | 0x8001 | ✓ Compatible |
| Tandy 200 | 0xA001 | ✓ Supported |
| Kyocera Kyotronic-85 | 0x8001 | ✓ Compatible |
| Olivetti M10 | 0x8001 | ✓ Compatible |

### Testing

Validated against original TextSweeper binary:
- ✓ All 80 lines tokenized correctly
- ✓ Code content byte-identical to original
- ✓ File size: 5348 bytes
- ✓ Proper line structure
- ✓ Correct token mappings

### Performance

- Tokenizes 80-line program in ~50ms
- ~67 bytes per line (variable length)
- 60-70% compression vs. ASCII source

### References

- Token format: http://fileformats.archiveteam.org/wiki/Tandy_200_BASIC_tokenized_file
- Tandy 200 reference: Archive Team wiki
- Model 100 docs: "Hidden Powers of the TRS-80 Model 100"
