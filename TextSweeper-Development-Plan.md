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

- [x] **Preserve flags during flood fill.** The nested checks at line 8070 skip the flag lookup for cells already processed. The chord routine also checks flags.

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
- [ ] Smoke-test the sidebar on a Tandy 200 and in DVI modes. Verify the changes on physical hardware when available.

## 2. Establish regression tests and a reproducible build

- [x] Capture the board, visible characters and CPU cycles at fixture checkpoints. Check the remaining count from the sidebar. Record the VirtualT revision, ROM checksum and clock values.
- [x] Cover corner, edge and interior starts, all four presets, and custom counts of 10 and 217. Check for the expected number of unique mines and exclude the clipped 3×3 neighborhood around the first click. Verify chords with too few flags, correct flags and an equal count of misplaced flags. Exercise loss, victory, replay and cancelled quit.
- [x] Add isolated ROM tests for gameplay routines and all eight embedded 8085 routines. Use fixed board inputs, whole-board comparisons, and direct CPU calls for the assembly routines.
- [x] Record setup cycles and reveal cycles separately. The benchmark verifies identical mine layouts and compares the entire board and display for each pair.
- [x] Assemble the current [mine placement routine](assembly_subroutines/SHIFT_VALID_MINES.8085.ASM) and compare it with the embedded bytes and relocation table.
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

## 4. Reduce memory if the measurements justify it

- [ ] Encode a tile as `32 * Y + X`. One byte per stack entry lets all 256 positions fit in the 320-byte Model 100 ALTLCD buffer. Use a stack depth counter that can represent 256.
- [ ] Prototype a 256-byte board in assembly. Use bits 0–3 for the adjacent count and bits 4–7 for mine, revealed, flagged and queued state. Compare total RAM and program size with the existing 1,536-byte board.
- [ ] Consider partial Fisher–Yates for memory savings. Keep eligible positions, selected mines and first-click exclusions in separate ranges of one pool. Remove `MI%` only once the selected range supports adjacency and loss display.
- [ ] Measure actual free RAM. The combined board, candidate pool and mine-list changes could save 1,576–2,404 bytes of array payload across 10–217 mines before code and metadata costs.

Defer the C rewrite, one-pass chording and row-offset tables until a benchmark supports them. Avoid caching array addresses across BASIC allocations that can move the arrays.
