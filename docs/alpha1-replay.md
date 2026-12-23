# Model 102 LCD replay diagnostic

This applies to the 6,166-byte [alpha.1 BA](../releases/v3.0.0-alpha.1/TSWEEP.BA), launched from the RAM menu without DVI. The reported sequence was loss, Play Again, Y, then `?UL Error in 78`. It also puts the earlier [dev.11 report](dev11-f8-diagnostics.md) in context. Both builds run the same loader on restart, but the reports alone do not establish a common cause.

## Hardware evidence

The saved statement pointer at 64419–64420 was 55, 145 (37175). The next three bytes were 140, 57, 52, the token and ASCII digits for `GOSUB 94`. This is the first subroutine call on line 78. The error occurs before the decoder is initialized on replay. The base at 63100–63101 was 1, 128 (32769).

| Address | Bytes read | Interpretation |
| ---: | --- | --- |
| 38537–38542 | 139 56 3 71 0 13 | Inside line 90, starting at the RESTORE token |
| 38663 | 153 151 93 0 | Line 93 points to 38809 |
| 38809 | 21 152 94 0 | Line 94 points to 38933 |

The headers of 93 and 94 match the published file. Line 90 does not. The published bytes at 38537–38542 are 139 56 57 58 73 37 (`RESTORE89:I%`). The zero at 38541 takes the place of the letter I and terminates the line early. The user saw no output from `LIST 94`. The LCD can overwrite the beginning of output with `Ok` when scrolling is disabled, so verify memory directly.

## Variable overlap

The 10 bytes at 64430–64439 after the direct commands were `69 153 139 150 139 150 222 150 222 150`. The five little-endian pointers were therefore 39237, 38539, 38539, 38622 and 38622. The last two reflect the direct-mode variables created during diagnosis. The start of variables (VARTAB, FBB2h) was **inside the program**. The BA including its zero link occupies 32769–38934.

The 23 bytes observed starting at 38539 match the initial BASIC variable records exactly.

| Bytes | Meaning |
| --- | --- |
| 3 71 0 13 11 128 | G$ points at the 13-byte version string at 32779 |
| 2 77 0 0 0 | M% = 0 |
| 2 80 0 0 0 | P% = 0 |
| 2 75 0 0 0 | K% = 0 |
| 2 66 | Start of B% |

## Reproducing the hardware signature

The photo shows the hidden BASIC entry at 39233 and the paste entry at 39235. The latter agrees with the independent read of 63909–63910. The ROM's text boundary (FBAE) is 39237, two bytes above the paste entry.

The test imports the released game unchanged and a separate 300-byte BASIC file to put FBAE at 39237. It terminates the second file's last REM two bytes early before launch. This leaves two extra zeros in the BASIC file area. It never writes a game byte, paste byte or system pointer to force the failure. The exact original file arrangement on hardware is unknown.

1. The Model 102 ROM rebuilds its directory by walking the BASIC files. The walk finishes two bytes early. When alpha.1 executes CLEAR at line 1, the scan at 2262h starts at 39235 and finds the paste terminator at 39237. The ROM removes two bytes, moving the start of variables from 39238 to 39236.
2. The file walk still disagrees with FBAE. At 0604h the ROM writes a BASIC line link over the new terminator at 39235. This happens before the game loads any 8085 routines.
3. With the emulator clock and keyboard timing in the test, choose 50 mines, open the center, reveal tile 18 and lose on tile 20. F%(2) holds the last safe screen offset, 26. F%(3) holds 20, F%(4) holds the board address 40416 and F%(5) holds the X mask 31. All four are valid values.
4. Y branches to line 1. CLEAR scans past the missing terminator into live variables and arrays. The first 26 it finds is the screen position at 39932. At 227Ah, HL is 39235 and BC is 697. At 6B9Fh the ROM moves memory and subtracts 697 from 39236, leaving **38539**. A different game can put the first 26 elsewhere.
5. The ROM rebuilds links over the moved data. The resulting bytes at 39231–39242 are exactly `0 0 0 0 75 153 20 0 224 157 31 0`. BASIC then creates the variables shown above inside the program. The loader cannot reach line 94. The saved statement pointer is 37175.

With identical files and keystrokes but the REM left intact, the ROM counted zero bytes at both CLEAR calls. The variable area stayed at 39238 and replay returned to the title with every BASIC byte intact.

The total displacement of 699 bytes occurred in **two separate CLEAR calls**. An earlier experiment that directly removed the paste terminator produced the same error in one call, but missed the directory and moved data.

The physical cause of the initial discrepancy is open. The photo does not identify the 298 bytes between the expected end of TSWEEP and the hidden BASIC entry. Ordinary deletion of a separate 300-byte BASIC program with KILL kept the two pointers aligned and passed replay. The emulator did not execute REXMGR's uninstall code. Two readings remain different in the reproduction. The reported link at 38440 was `160 63` versus `160 150` in the emulator. Address 39936 held 21 on hardware and 4 in the test after replay. The latter address receives board data in this reproduction. Do not try to repair the damaged copy by editing one link.

## Restart change and 8085 audit

Alpha.2 omits the redundant startup CLEAR. Play Again and F8 → Title use RUN, which resets BASIC state without calling the paste deletion routine on the tested ROM. This avoids the corruption path. It cannot repair an already damaged program or directory.

With the same two-byte gap and matching FBAE, alpha.2 passed the same loss and Y, F8 → Title and 16 further loss/replay cycles. Each build also passed 64 ordinary Model 102 LCD replays across 24 and 32 KiB, first and relocated file positions.

The optional instruction monitor in [ml_audit.rs](../tests/ml_audit.rs) uses the live array headers of the minified builds. Across the 40 platform cases for each build it checked 1,026,413 non-stack stores in alpha.1 and 1,026,400 in alpha.2. No store failed the checks.

| Routine | Allowed data writes |
| --- | --- |
| Bounds | Four result bytes in C% |
| Decoder | Code and tables in C%, E%, F% and W% |
| Relocator | Two-byte operands named by the three relocation tables |
| Placement and loss | Board bytes, placement or loss cursor and loss display offset |
| Reveal | Board bytes, first four F% words and group bitmap |
| Row renderer | Current 32-byte D$ string buffer |

The six-bit payloads occupy 38, 34, 282, 386 and 62 bytes for bounds, relocation, placement, reveal and row rendering respectively. They fit exactly. On every supported board the bitmap needs one byte per 64 tiles. Its space before the reveal code is twice the number of extra integer elements (tile count divided by 128).

These routines depend on the BASIC caller. In particular, the loss iterator scans until the next mine and requires exactly one call per mine. The renderer receives a nonempty 32-byte string. The relocation tables must retain their zero sentinel. The monitor checks stack stores against the array end and system area, and replay compares the title stack pointer. This is runtime coverage of valid game paths, not a proof for arbitrary corrupt inputs.

## Run the tests

Use the [platform matrix instructions](../tools/README.md#run-the-platform-matrix), adding `--cfg ml_audit` to rustc for instruction checks. The historical control requires the published BA. The new candidate needs the final two-byte zero link exactly once.

```sh
old=releases/v3.0.0-alpha.1/TSWEEP.BA
new="$work/TSWEEP.BA"
"$work/rom-matrix" 102 0 "$roms" - "$old" --lcd-replay 32 named --alpha1-control
"$work/rom-matrix" 102 0 "$roms" - "$new" --lcd-replay 32 named --directory-gap
for game in "$old" "$new"; do
  for ram in 24 32; do
    for launch in named relocated; do
      "$work/rom-matrix" 102 0 "$roms" - "$game" --lcd-replay "$ram" "$launch"
    done
  done
  python3 -B tests/benchmark_platforms.py "$work/rom-matrix" "$roms" "$dvi" "$game"
done
```
