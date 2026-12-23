# TextSweeper development plan

**Baseline** · [Grimakis/TextSweeper v2.7.5](https://github.com/Grimakis/TextSweeper/releases/tag/v2.7.5) · [BASIC source at 6551942](https://github.com/Grimakis/TextSweeper/blob/655194263c26ce730edb59f57a4ad1f74167003f/src/TSWEEP.DO)

Fix the visible gameplay defects first. Keep the interface in BASIC and move adjacency counting into 8085 assembly before changing the mine selector. In the Model 100 ROM tests, adjacency counting accounted for **63% of setup cycles** and the assembly selector accounted for **1.8%**.

Capture the v2.7.5 regression baseline before editing gameplay. Run the fixtures on the published packed `.DO` and tokenized `.BA`, then repeat them on both candidate artifacts. The [development tools guide](tools/README.md) records the build recipe, ROM identity and fixture commands.

## 1. Correct gameplay and display behavior

The line numbers below refer to the original BASIC source before packing.

- [x] **Seed the generator once per game.** Line 4020 previously read seconds twice and omitted hours. Capture the clock once and use a five-digit negative seed. Astra's Model 100 ROM test reported 86,400 distinct generator states from −10,000 through −96,399. Different states can produce the same board.

  ```basic
  4020 TM$=TIME$:SE=-10000-3600*VAL(LEFT$(TM$,2))-60*VAL(MID$(TM$,4,2))-VAL(RIGHT$(TM$,2))
  ```

- [x] **Preserve flags during flood fill.** The neighbor routine skips packed values of 32 or greater. The BASIC chord routine also checks flags.

  ```basic
  8070 IF S%(TX%,TY%,0)<2 THEN IF S%(TX%,TY%,1)<>1 THEN POKE AL%+W%,TX%:POKE AL%+W%+1,TY%:W%=W%+2:S%(TX%,TY%,0)=S%(TX%,TY%,0)+2
  ```

- [x] **Keep setup messages off the board.** Lines 4002 and 4400 write the messages in the sidebar and the normal sidebar refresh restores the label. The old cleanup at line 4700 erased any flags in the message area from the display.
- [x] **Restore bottom-row digits.** Line 18020 uses the cached character code. The old code passed raw counts to `CHR$`, which produced control characters.
- [x] **Preserve branch targets while packing.** Use `IF … THEN <line>` at lines 8160 and 14300 so the pinned CLI renumbers the flood-fill and invalid custom input branches. The newer CLI also resolves the stale cancelled-quit destination in the published baseline.

  ```basic
  18020 IF S%(TX%,7,0)>1 THEN T%=S%(TX%,7,1)
  ```

**Acceptance checks**

- [x] On Easy, flag the cell one row above or one column left of the starting position, then reveal from the start. The flag stays visible and the safe cell stays in the remaining count. Unflagging and revealing it decrements the count exactly once.
- [x] Flag a cell within the former setup-message area and outside the first flood. The flag stays visible and set in memory.
- [x] Force a bottom-row redraw with digits, blanks, hidden cells and flags present. Compare the complete row before and after. Also open and close Help.
- [x] Verify one clock read at midnight and 23:59:59. With a fixed time, difficulty and starting cell, repeated runs reproduce the board.
- [x] Smoke-test the sidebar with the Tandy 200 ROM and DVI firmware in emulation.
- [ ] Verify the changes on physical hardware when available.

## 2. Establish regression tests and a reproducible build

- [x] Capture the board, visible characters and CPU cycles at fixture checkpoints. Check the remaining count from the sidebar. Record the VirtualT revision, ROM checksum and clock values.
- [x] Cover corner, edge and interior starts, all four presets, and custom counts of 10 and 217. Check for the expected number of unique mines and exclude the clipped 3×3 neighborhood around the first click. Verify chords with too few flags, correct flags and an equal count of misplaced flags. Exercise loss, victory, replay and cancelled quit.
- [x] Add isolated ROM tests for gameplay routines and all eight embedded 8085 routines. Use fixed board inputs, whole-board comparisons, and direct CPU calls for the assembly routines.
- [x] Record setup cycles and reveal cycles separately. The benchmark verifies identical mine layouts and compares the entire board and display for each pair.
- [x] Assemble the baseline [mine placement routine](assembly_subroutines/SHIFT_VALID_MINES.8085.ASM) and compare it with the embedded bytes and relocation table.
- [ ] Automate assembly-to-DATA parity checks in CI.
- [x] Strip comments before converting hex and reject invalid byte tokens. Test the commented example from the tools guide.
- [x] Pin the release CLI and reusable workflow. Reproduce the published v2.7.5 artifacts byte-for-byte with CLI 0.9.7, then build the candidate with CLI 0.15.0. Use the pinned CLI for size comparisons. The shared workflow still refers to its build action through `v1`.
- [x] Align the README, changelog and variable reference with the source version.
- [ ] Explain the byte differences between the historical Python build and the published release if results from the two pipelines need to be compared.

## 3. Optimize in measured order

| Order | Change | Decision criterion |
|---|---|---|
| 1 | Test integer variables for the count and temporary address calculations. Check all uses of `N` and existing `N%` before merging them. | Keep the change if CPU cycles fall and nested loops, replay and chord behavior remain correct. |
| 2 | Update just the remaining count during ordinary play. Retain a full sidebar redraw after overlays and setup. | Check digit transitions from 100 to 99 and 10 to 9, plus cancelled quit. |
| 3 | **Implemented.** Lines 4600–4660 call one 8085 routine with the existing board layout. | The Model 100 ROM benchmark matched every board and display. Setup cycles fell 60.3% at the median across 26 paired cases compared with checkpoint `810cfe0`. |
| 4 | Move flood fill into assembly. Mark cells when queued, skip flags and decrement the remaining count once per safe reveal. | Compare final board state, stack peak, display and reveal cycles for small and large openings. |

### Benchmark reference

The initial assembly implementation reduced the median full first-click cost by 33.0%, including reveal. On its own, reveal cost rose 2.3% and board preparation after difficulty selection rose 29.5%. The tokenized build grew from 5,346 to 5,783 bytes. These figures are from the Model 100 ROM harness.

Unrolling the two mandatory cells in each row reduced median routine-only cycles by 17.9% across 36 fixed mine lists. The assembled routine shrank from 99 to 98 bytes, the BASIC array from 104 to 102 bytes, and the tokenized build from 5,783 to 5,778 bytes. The full first-click median was unchanged at 0.1% precision across the 26 paired game runs. The routine uses at most eight bytes of stack for its saved registers.

Against checkpoint `8504d65`, patching the selector once per board reduced median setup cycles by 9.0%. Recording each mine in the same 8085 call reduced setup cycles by a further 27.6% compared with that intermediate build. The final build uses 34.1% fewer setup cycles and 11.7% fewer cycles for the full first click than the checkpoint, based on 26 matched boards. The ordered mine list, board, and display matched in every run. The tokenized build grew from 5,778 to 6,001 bytes.

Against checkpoint `7dadde4`, moving jump patching to 8085 with decimal `DATA` reduced median first-click setup cycles by 16.0% and increased title startup cycles by 8.0%. After switching to printable strings and an 8085 decoder, the combined change reduced title startup cycles by 46.9%, board preparation by 9.2%, first-click setup by 22.6%, and the whole first click by 3.4%. The reveal phase took 2.2% more cycles. All 26 paired runs matched the ordered mine list, board and display. The tokenized build shrank from 6,001 to 5,865 bytes. The three affected integer arrays use 94 additional bytes of payload for the helpers and relocation tables.

The review used 24 center-start configurations across four presets and six simulated clock values. Percentages below are median changes in reveal cycles against the original Python-built game. The clock and keyboard were simulated using the Model 100 ROM and the [VirtualT CPU core](https://github.com/Grimakis/VirtualT).

| Variant | Change in reveal cycles |
|---|---:|
| Flag check using AND | +14.6% |
| Nested flag checks | +4.8% |
| Convert C and N to integers, reusing N% | −7.4% |
| Integer conversion, nested checks and sidebar setup messages | −2.6% |

The integer result includes the effect of variable reuse. The separate 5,336-byte experimental build used a dedicated pointer variable. Benchmark the exact release candidate again. Physical hardware, Tandy 200 and DVI behavior remain unverified.

### Group bitmap prototype against checkpoint `b9ac6ee`

The 32×8 prototype uses 32 summary bits, one per eight consecutive tiles. The [8085 routine](assembly_subroutines/QUEUE_NEIGHBORS.8085.ASM) sets a group bit while queuing a tile, selects the highest pending ID, and clears the group bit when its last pending tile is taken. BASIC renders the returned tile. A successful chord shares this routine after BASIC counts flags. The priority rule changes the order in which an opening appears.

The [paired benchmark](tools/README.md#benchmark-first-click-setup) compared both tokenized builds using CLI 0.15.0 and VirtualT `8cea0d1` with the Model 100 ROM. All 26 center openings matched the ordered mine list, logical board and display. An additional 36 edge and corner openings matched, as did 12 wrong-flag chord loss screens.

| Phase | Median paired cycle change |
| --- | ---: |
| Title startup | +1.2% |
| Board preparation | +3.9% |
| First-click setup | −0.4% |
| Reveal through next key poll | −6.7% |
| Whole first click | −4.7% |

First clicks used 1.0% to 9.8% fewer cycles. At clock 3600 the 10-mine reveal fell from 53,671,222 to 48,157,501 cycles and the 217-mine reveal fell from 1,997,880 to 1,978,609. Successful chords across six Easy seeds used 42.1% fewer median paired cycles, including the move of the second chord pass to assembly.

The selector adds CPU work inside assembly. Across 180 interior positions with eight fresh neighbors, the checkpoint enqueue call took 1,237 median cycles and the bitmap enqueue-and-select call took 3,605. With all neighbors revealed, those figures were 1,013 and 1,331. These direct calls cover different amounts of work. The full reveal measurement includes the BASIC stack operations removed by returning a tile directly.

The old 256-entry stack occupied reserved ALTLCD space. The four-byte summary lives in BASIC memory. The tokenized program grew from 6,134 to 6,265 bytes and the resident program, variables and arrays grew by 273 bytes (7,103 to 7,376 on Easy). The 256-byte board and mine list allocations held steady. The benefit on this machine is faster reveals and independence from ALTLCD. Larger boards need separate measurements.

### Flood-fill neighbor traversal against checkpoint `db29ff8`

For each revealed zero, BASIC prints a blank and calls the existing bounds routine. The [8085 neighbor loop](assembly_subroutines/QUEUE_NEIGHBORS.8085.ASM) walks that rectangle in row-major order, marks eligible tiles as queued and appends their IDs to ALTLCD. BASIC still pops the stack, updates the remaining count, renders each tile and handles chords. The algorithm remains linear in the number of revealed tiles.

All 26 paired Model 100 ROM runs matched the checkpoint's ordered mine list, board state and display. The [setup benchmark](tools/README.md#benchmark-first-click-setup) used CLI 0.15.0 and VirtualT `8cea0d1`. The reveal interval includes BASIC rendering and the return to keyboard polling.

| Phase | Median change in cycles |
| --- | ---: |
| Title startup | +9.5% |
| Board preparation | +3.7% |
| First-click setup | −0.1% |
| Reveal | −55.7% |
| Whole first click | −45.1% |

Every first click improved, by 3.4% to 61.1%. At clock 3600 the 10-mine reveal fell from 142,128,906 to 53,671,222 cycles. The 217-mine reveal fell from 2,696,806 to 1,997,880 cycles. Large openings benefit most because the interpreter previously computed an address and read a packed byte for each neighbor of every blank.

The new routine loads at startup. The tokenized build grew from 5,925 to 6,134 bytes. The resident BASIC program, variables and arrays grew by 310 bytes at the first post-reveal poll. Board and mine-list allocation stayed the same.

## 4. Pack the 32×8 board

The prototype packs count and state into one byte per tile. It selects mines directly from that board in the original rank order, using the queue bit temporarily to protect the first-click footprint. The mine list and reveal stack store one-byte tile IDs. The separate 512-byte candidate pool is gone.

Compared with `69fd19c`, all 26 paired Model 100 ROM cases matched the ordered mine list, logical board state and visible display. The benchmark used the pinned 0.15.0 CLI and VirtualT revision `8cea0d1`.

| Measurement | Packed result |
| --- | --- |
| Board state payload | 1,536 → 256 bytes (83.3% less) |
| Board, mine list and candidate pool including BASIC array headers | 2,118 → 282 bytes at 10 mines and 2,946 → 490 bytes at 217 mines (86.7% and 83.4% less) |
| Entire resident BASIC program, variables and arrays at first reveal | 8,595 → 6,773 bytes at 10 mines and 9,423 → 6,981 bytes at 217 mines |
| Median cycle change | Startup −5.9%, board preparation −8.3%, setup −4.3%, reveal −3.3% |
| Whole first click | Median −3.4%, ranging from −15.0% to +7.6% |
| Tokenized artifact size | 5,865 → 5,925 bytes |

Resident BASIC figures exclude the string heap and the reserved ALTLCD area. Separate measurements on 36 fixed mine lists put the median adjacency-only cycle change at −10.7%. [Benchmark commands](tools/README.md#benchmark-first-click-setup)

An additional 36 corner and edge openings matched the baseline board, mine order and display. Across six Easy seeds, a flag toggle rose from about 152,000 to 164,000 median cycles. Chord and bottom-row redraw costs fell by 21.8% and 3.6%, respectively, using the median paired deltas.

For a future 32×16 board, widen tile IDs, ranks and mine counts where required, parameterize the bounds and stride, and allocate a reveal stack sized for the expanded board. The 32×8 byte layout remains sufficient for each tile's state.

Defer the C rewrite, one-pass chording and row-offset tables until a benchmark supports them. Avoid caching array addresses across BASIC allocations that can move the arrays.

## Floyd placement on the 32×8 board

The [8085 routine](assembly_subroutines/PLACE_MINE.8085.ASM) uses the packed mine bit as its membership test. With K eligible tiles and M mines, BASIC draws one rank in 0…j for each j from K−M through K−1. If that rank already has a mine, the routine uses j. All previous draws selected smaller ranks, so j is free. Assuming uniform bounded draws, this samples a uniform subset. The ROM seed is unchanged. Repeating a clock and opening reproduces the new layout.

Each rank skips up to three protected row segments. Each mine increments its clipped footprint, including itself. Placement takes Θ(M) work and constant auxiliary storage on an initialized board. Loss scans forward through at most 256 tiles in total, returning one screen offset per mine to BASIC. The scan costs O(N) for N tiles. The display still uses BASIC `PRINT @`.

### Model 100 ROM results against 2832038

The [setup benchmark](tools/README.md#benchmark-first-click-setup) used `--different-layouts` with 26 paired center openings. The pairs share clock and difficulty. Each board passed independent mine count, protection and adjacency checks.

| Phase | Median paired cycle change |
| --- | ---: |
| Title startup | +2.1% |
| Board preparation | −0.4% |
| First-click setup | −40.4% |
| Mine hit through replay prompt | −14.8% |

Loading the larger combined routine moves work to title startup. Setup drops the repeated board scans, temporary protection writes and separate count pass. The first loss prototype returned tile IDs and increased loss cycles by 13.3%. Returning screen offsets removed the BASIC coordinate arithmetic and brought loss below the checkpoint. Whole first clicks varied from −85.2% to +177.7% because the flood sizes changed. The reveal algorithm stayed the same.

The CLI tokenized output shrank from 6,265 to 6,085 bytes before the two-byte RAM end link. Resident BASIC program, variables and arrays now total 7,218 bytes at all tested mine counts, down from 7,376 on Easy and 7,564 at 217 mines. The board occupies 264 bytes including its array header. The string heap and reserved ALTLCD buffer are outside the resident measurement. Tile IDs and ranks still need widening for larger boards.

## Left pane and shared Help overlay

The status pane occupies columns 0–7. Help replaces the upper-left 40×8 area on every display. Closing it rebuilds the pane and prints eight rows from the packed board, using one 32-character string. The same [row formatter](assembly_subroutines/BOARD_ROW.8085.ASM) can repair just the last LCD row. Cancelling F8 restores the cursor or the active Help overlay.

Against `0e23aba`, all 26 paired Model 100 ROM openings matched the board and the complete display after rotating each baseline row by eight columns. The median whole first click used 0.4% fewer cycles. Board preparation took 1.5% more. Resident BASIC fell from 7,218 to 7,111 bytes and the tokenized program from 6,085 to 5,910 bytes before the RAM end link.

Across the six Easy clocks, opening Help took 29.9% fewer cycles. Closing Help took 5.4% more because the game reconstructs each tile from state. Repairing the last row took 76.1% fewer cycles. Flag and unflag costs stayed within 0.2% of the checkpoint. The 40- and 80-column coordinate tests use a Model 100 ROM projection. Native Tandy 200 and DVI displays still need testing.

## BASIC board geometry

Development build 3.0.0-dev.4 separates the packed row width from the screen stride and board origin. Board allocation and assembly still target 32×8 in this checkpoint. Creating frequently used reveal variables first reduced BASIC lookup costs.

All 26 Model 100 openings matched `e63a7fa` in board state and display. Median cycle changes were +8.2% for title startup, −5.6% for board preparation, +4.5% for first-click setup, −8.9% for reveal and −5.4% for the whole click. Resident BASIC increased from 7,111 to 7,235 bytes. The CLI output grew from 5,910 to 6,004 bytes before the end link.

## Word-sized tile IDs and ranks

The 8085 routines in 3.0.0-dev.5 accept 32- and 64-column boards. BASIC passes the rank in HL and uses A to select placement or loss. The iterator starts at −1, so tile 255 is a normal ID. Neighbor traversal computes a 16-bit offset and scans the configured number of bitmap bytes. The largest planned field needs 192 groups of eight tiles, so the group index still fits in one byte.

Tests supply separate buffers for 32×16, 32×24, 64×8, 64×16 and 64×24. They exercise clipping, collisions, adjacency, bitmap updates, pending IDs and loss offsets. A ROM fixture passes ranks 255 and 1,531 through BASIC and forces a fallback to 256. The game still allocates 256 board bytes and four bitmap bytes. Before enabling other sizes, resize both buffers, move the neighbor code past the expanded bitmap and update the empty check at line 7300.

Compared with `838bf5a`, all 26 opening boards and screens matched. Median cycle changes were +9.0% for title startup, +2.8% for board preparation, −1.6% for setup, +0.2% for reveal and −0.4% for the whole first click. The wider routines add code to load and relocate. Resident BASIC grew from 7,235 to 7,671 bytes and tokenized size from 6,004 to 6,326 bytes before the end link.

## Dynamic board and bitmap allocation

In 3.0.0-dev.6 the board uses one byte per tile and the bitmap uses one byte per 64 tiles. The neighbor code immediately follows the bitmap. The 10-byte parameter header, 284-byte routine with relocation table and BASIC array headers are excluded from this table.

| Board | Board bytes | Bitmap bytes | Combined bytes | Neighbor code starts at |
| --- | ---: | ---: | ---: | --- |
| 32×8 | 256 | 4 | 260 | `NB%(7)` |
| 32×16 or 64×8 | 512 | 8 | 520 | `NB%(9)` |
| 32×24 | 768 | 12 | 780 | `NB%(11)` |
| 64×16 | 1,024 | 16 | 1,040 | `NB%(13)` |
| 64×24 | 1,536 | 24 | 1,560 | `NB%(17)` |

Line 5000 checks relocation once per action. The assembly scan returns −1 after the last pending group, removing the fixed two-word BASIC test. The square counter occupies exactly eight columns even when it crosses 1,000.

All 26 paired 32×8 openings matched the Step 4 build in board and display. Median cycle changes were +1.3% for startup, +2.2% for preparation, +0.4% for setup, −3.1% for reveal and −2.1% for the whole first click. Resident BASIC increased by 32 bytes to 7,703. The CLI output increased by 17 bytes to 6,343 before the RAM end link.

Model 100 ROM tests configured all six sizes before loading the assembly and checked the entire board and bitmap after flood fill and Help. The larger displays were simulated. The normal game still starts at 32×8. Size selection must set geometry before the loader runs.

## Hardware-aware size selection

In 3.0.0-dev.7, the internal Model 100/102 LCD retains the original Space → difficulty flow. A Tandy 200 offers two sizes, a 40-column DVI offers three, and an 80-column DVI offers all six. Selecting a valid digit opens the difficulty screen. The loader uses the selected geometry to allocate the bitmap and patch bounds before the first game action. The 40×8 LCD still loads assembly before the title. Difficulty and custom mine counts remain unchanged.

The ROM tests substitute display readings and exercise the actual menu, including unavailable keys, all six allocations and a 64×24 loss followed by a 32×8 replay. Native Tandy 200 and DVI testing remains outstanding. All 26 Model 100 board and screen comparisons matched development build 6. Median first-click cycles increased by 0.2%. Resident BASIC grew from 7,703 to 8,008 bytes and CLI output grew from 6,343 to 6,648 bytes before the RAM end link.

## Difficulty scaling

In 3.0.0-dev.8 the selected area divided by 256 multiplies each preset and the custom maximum. The custom minimum stays at 10. The menu and placement use the same calculation at line 32100. See the [mine counts by board size](README.md#difficulty-options).

Model 100 ROM tests with projected display coordinates verified the menus, actual mine counts, first-click protection, adjacency and flood fill across all 24 preset combinations and both custom endpoints on all six sizes. With 10 mines on 64×24, the midnight center opening revealed all 1,526 safe cells and won immediately. The custom prompt rejected 9 and one above each maximum.

The 26 paired 32×8 openings matched the Step 6 board and display. Computing and formatting the counts increased median board preparation cycles by 8.8%. Median first-click cycles increased by 0.6%. Resident BASIC increased from 8,008 to 8,158 bytes and the tokenized file grew from 6,648 to 6,788 bytes before the two-byte RAM end link.

## Step 8 platform validation

In 3.0.0-dev.9 the Tandy 200 reads rows and columns at EF08h and EF09h. The old addresses EF06h and EF07h held the cursor position. On an 80-column DVI that left the menu at two choices and the screen stride at 40. The projected tests had supplied dimensions at the same incorrect addresses.

All 31 combinations passed in emulation. The Model 100 and 102 each have one LCD size and the Tandy 200 has two. Each model also has three sizes on the 40-column DVI and six on the 80-column DVI. The tests verify size selection, the sidebar, protected openings, counts, flood fill, flags, Help restoration, F8 cancellation, chording, loss, replay, victory with 10 mines and a maximum-density corner opening. The driver compares packed tiles against an independent traversal and checks the corresponding screen characters. Physical displays, keyboard feel and file transfer remain untested.

[All 31 measurements](docs/platform-benchmark.csv) and [reproduction instructions](tools/README.md#run-the-platform-matrix) are available. The table shows the Model 100 with an 80-column DVI. Times are millions of emulated host CPU cycles for one run per case.

| Size | Setup | Hard opening | Tiles opened | Max mines, corner opening | Help restore | Resident bytes |
|---|---:|---:|---:|---:|---:|---:|
| 32×8 | 7.04 | 12.21 | 46 | 14.99 | 1.61 | 8,158 |
| 32×16 | 7.88 | 10.57 | 18 | 28.19 | 1.61 | 8,418 |
| 32×24 | 8.72 | 12.89 | 12 | 41.45 | 1.61 | 8,678 |
| 64×8 | 7.60 | 11.56 | 24 | 28.18 | 1.61 | 8,418 |
| 64×16 | 9.01 | 18.71 | 28 | 54.65 | 1.61 | 8,938 |
| 64×24 | 10.42 | 31.13 | 60 | 81.76 | 1.61 | 9,458 |

Setup starts at Space on the title and ends at the first playable keyboard poll after choosing Hard. Opening measures Space through the next poll, including placement, traversal and drawing. The clock seed varies with setup time. For example, 32×16 opened fewer tiles than 32×8 and finished sooner. The dense corner test limits flood size and shows the effect of increasing placement from 217 to 1,302 mines. Help always restores the same 40×8 area, keeping its cost nearly constant.

Resident bytes span BASIC program start through the end of arrays after the Hard opening. Every additional 256 tiles cost 256 board bytes and four bitmap bytes. The smallest observed stack gap was 2,665 bytes on the Tandy 200 with an 80-column DVI at 64×24. This measures stack pointer minus array end at one poll. String storage and transient stack growth can consume some of that space.

The 26 paired Model 100 LCD cases matched dev.8 for board, display, timing and resident size. The RAM-ready tokenized file remains 6,790 bytes including the end link.

## Automatic DVI width

In 3.0.0-dev.10, all DVI menus use 40 columns and offer all six sizes. Line 15100 switches to 80 columns for 64-wide fields after difficulty or custom count validation. Replay returns through line 115, while confirmed F8 and declining replay share the exit at line 23500. Cancelling F8 leaves the board width unchanged.

The emulator matrix passed all 40 cases, covering four LCD configurations and all six sizes on three DVI hosts launched in both widths. The 26 paired Model 100 LCD cases matched dev.9 for board and display. The RAM-ready program grew by 37 bytes to 6,827 bytes.

## Integrated neighbor bounds and six-bit DATA

3.0.0-dev.13 moves clipping for neighbor queuing into the 8085 routine. It derives the rectangle from the center tile and board dimensions, eliminating BASIC bounds calculations for each expanding blank. BASIC still renders the board, counts flags for chording and protects the first click. The new loader stores three machine-code bytes in four printable characters instead of six. Its decoder costs nine extra bytes, offset by shorter DATA strings.

These are median paired cycle changes against dev.11 for 26 Model 100 LCD openings on 32×8 boards. Resident memory is measured after the first reveal. The two isolated builds show where the gains came from.

| Build | Tokenized bytes | Resident bytes | Title startup | Reveal | Whole first click |
| --- | ---: | ---: | ---: | ---: | ---: |
| dev.11 | 6,881 | 8,249 | baseline | baseline | baseline |
| Integrated bounds only | 6,832 | 8,198 | +0.4% | −12.0% | −8.4% |
| Six-bit DATA only | 6,475 | 7,853 | −6.2% | ~0% | +0.1% |
| dev.13 combined | 6,428 | 7,802 | −5.7% | −12.0% | −8.4% |

Board preparation fell 0.1% and first-click setup rose 0.4% in the combined build. Whole first-click savings ranged from 0.2% to 19.5%. Another 96 matched openings across four presets saved a median 9.0% for the whole click and 12.5% for reveal. All 122 openings matched the baseline board and screen and used fewer whole-click cycles.

All 40 platform configurations and 42 F8 replay cases passed in emulation. The intermittent hardware UL error remains unexplained.

## Native tile processing

3.0.0-dev.14 processes direct clicks and queued tiles in the same 8085 routine. The queue selector falls through to the tile processor. A blank glyph requests expansion on the next call. BASIC prints each glyph, counts flags for chords and handles win and loss screens. This eliminates the per-tile BASIC coordinate calculation, memory reads and writes, mine test, glyph calculation and count update.

The Model 100 ROM benchmark compared the packed dev.13 and dev.14 builds on 32×8 boards. The 26 standard openings matched for board, mine order and screen. Median paired cycle changes were −52.6% for reveal and −35.8% for the whole first click. Whole-click savings ranged from 5.7% to 53.9%. Title startup changed by −0.3%, board preparation by +2.1% and first-click setup by −0.6%. See [individual cycle counts](docs/benchmark-dev13-dev14.csv).

A second pass used 24 clock values per preset, (3673*i+23) modulo 86400 for i=0 through 23. All 96 board and screen pairs matched, with median reductions of 53.1% for reveal and 36.7% for the whole first click. A subsequent click on the nearest covered safe number across the 24 standard preset cases saved a median 6.6% from keyboard poll to keyboard poll, excluding travel.

The tokenized program grew from 6,428 to 6,459 bytes. Resident BASIC memory after opening grew from 7,802 to 7,925 bytes. The extra 123 bytes are independent of board size. Board storage remains one byte per tile plus one bitmap bit per eight tiles. All 40 platform configurations and 42 Model 102 F8 checks passed in emulation.
