# Model 102 DVI investigation of UL in packed line 82

The failure remains unexplained. Use the original 3.0.0-dev.11 packed program. The RAM-ready BA is 6,881 bytes with SHA-256 `3596dd7c33266312be5e943bccb9ae4232ea0e95dbd46b0b3c5c02730cb0d23f`.

## Capture the failed statement

If the Model 102 displays `?UL Error in 82`, stay at the BASIC prompt. Before RUN, CLEAR, editing or loading another file, enter these direct commands one line at a time.

```basic
?PEEK(64419),PEEK(64420)
P=PEEK(64419)+256!*PEEK(64420)
?PEEK(P+1);PEEK(P+2);PEEK(P+3)
LIST 82
LIST 96-98
```

The first pair is the ROM's saved statement pointer at FBA3h, low byte first. The variable P holds the combined address. The next three bytes identify the operation and its two ASCII digits for this packed BA.

| Bytes | Failed lookup |
|---|---|
| 140 57 56 | GOSUB 98 |
| 139 56 49 | RESTORE 81 |
| 140 57 54 | GOSUB 96 |

Capture the actual numbers even if they differ. A different tokenization or spaces can change these bytes. A lookup can fail because an earlier line link or line number interrupted the search. The failed lookup alone does not prove the target is damaged.

## Evidence

- F8 invokes packed line 62 through the ROM event handler. T branches from line 63 to line 1, which executes CLEAR. The Model 102 ROM reset SP at 3F78h and rebuilt line links. At the title input poll SP returned to E069h, the F8 vector at F95Fh–F961h reset to zero and the BASIC file and array pointers matched cold startup.
- In the 32 KiB trace the text started at 8001h. Line 82 resolved all three targets after both size selections. The DVI was still in 40 columns during both loader calls.
- A temporary instrumented emulator watched for value-changing program writes during 15 trials each at 24 and 32 KiB. Cases included F8 before and after reveal, Help, flagging, resume, and key presses timed during drawing and reveal. During initial drawing F8 was not yet active, so those trials retried at the keyboard poll. No program changes were observed after startup. A 16 KiB configuration gave OM in line 46 on the first board, a different failure.
- The repository ROM matrix compares the relocated program after each normal input and checks stack and BASIC pointers on return to the title. It also checks the Model 100/102 F8 vector. The 40 cases passed, including repeated 32×24 and 64×24 games in one session for each DVI host and initial width.
- In separate disposable emulator runs, intentionally damaging the target line numbers produced UL in 82 and verified all three diagnostic results above. These controls establish what the error reports. They do not establish that corruption occurred on the original hardware.

## F8 after the completed first reveal

The reported F8 timing was after the initial reveal finished. With the Model 102 ROM and 40-column DVI, a 32×24 Classic game with 108 mines and 35 open tiles reproduced the 625 counter and seven visible rows of numbers in the photograph. This matches the visible portion only. The hidden mine positions on the physical machine are unknown.

Build the probe using the [platform matrix instructions](../tools/README.md#run-the-platform-matrix) and use the dev.11 tokenized file. This optional diagnostic depends on that build's keyboard timing and packed line numbers.

```sh
for ram in 24 32; do
  for launch in direct named relocated; do
    "$work/rom-matrix" 102 40 "$roms" "$dvi" "$work/TSWEEP.BA" --dev11-f8 "$ram" "$launch"
  done
done
```

All 98 original links in the BA match the expected line offsets at base 8001h. The last line ends at offset 6878 and the final two bytes are zero. The probe checks the original links before comparing the running program with the relocated image.

The direct case runs the injected program. The named case imports TSWEEP.BA into the emulated RAM directory and runs it with `RUN"TSWEEP"` after `SCREEN 1`. The relocated case adds an eight-byte BASIC file first. On 32 KiB the named and relocated start addresses were 8001h and 8009h. On 24 KiB they were A001h and A009h. These cases do not simulate serial or disk transfer.

The probe advances the RTC to 113,500,000 oscillator cycles before the first Space on the board to compensate for differences in loading time. It compares the second menu and gameplay polls with the first game’s line numbers. Each trial begins with the same completed opening, waits between zero and 30 emulated seconds, presses F8 and T through the keyboard matrix, and selects 64×24. The probe verifies the title stack and trap state, the program bytes, the second difficulty poll after the loader, and the next board's first reveal.
