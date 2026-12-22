# TextSweeper BASIC Variables Documentation

This document describes all variables used in TextSweeper, their types, purposes, and valid ranges.

## Game State Variables

### `M`
- **Type:** Integer
- **Purpose:** Minefield generation flag
- **Values:** `0` = mines not generated, `1` = mines generated
- **Used in:** Lines 4000, 4200

### `MC%`
- **Type:** Integer
- **Purpose:** Mine Counter - tracks number of unrevealed non-mine cells remaining
- **Initial Value:** `BC% - MN%` (total cells minus mines)
- **Range:** 0 to 246
- **Used in:** Lines 5070, 15100, 17300, 3200
- **Notes:** Decrements on each reveal; when `MC%=0`, player wins

### `MN%`
- **Type:** Integer
- **Purpose:** Number of mines in the game
- **Range:** 10 to 217 (custom) or preset (30, 36, 46, 52)
- **Set in:** Lines 14130 (difficulty presets), 14250 (custom)
- **Used in:** Array dimensioning, loops

## Field Dimensions & Display

Lines 120–125 define the board geometry. `BW%` and `BH%` are the board width and height. `BO%` is the screen offset of tile zero. `BC%` is the tile count, and `XM%` and `YM%` are the maximum zero-based coordinates. Width is a power of two so `ID AND XM%` extracts the column. Row addresses in the board advance by `BW%` bytes. Help covers only the first 32 tiles of the first eight rows.

### `YO%`
- **Type:** Integer
- **Purpose:** Y Offset - number of columns per row (screen width)
- **Values:** `40` (40-column mode) or `80` (80-column mode)
- **Set in:** Lines 100, 115
- **Used in:** PRINT @ position calculations. Board tiles use `Y%*YO%+X%+BO%`. The left pane uses columns 0–7.

## Cursor Position

### `X%`
- **Type:** Integer
- **Purpose:** Current cursor X coordinate (column)
- **Range:** 0 to 31
- **Initial:** 16 (center of field)
- **Movement:** Lines 3500-3560

### `Y%`
- **Type:** Integer
- **Purpose:** Current cursor Y coordinate (row)
- **Range:** 0 to 7
- **Initial:** 3 (center of field)
- **Movement:** Lines 3500-3560

## Loop Counters & Temporary Variables

### `N`, `N%`
- **Type:** Floating point for `N`, integer for `N%`
- **Purpose:** Global loop counters.

### `C%`
- Holds the safe cell's adjacent mine count from 0 to 8 for display at lines 7160–7170.

### `TX%`, `TY%`
- Hold temporary coordinates during chord checks, bounds pointers during setup, and the code and parameter addresses for placement and loss.

### `CX%`, `CY%`
- **Type:** Integer
- **Purpose:** Coordinates of the current flood-fill tile
- **Range:** CX%: 0-31, CY%: 0-7
- **Set in:** Line 5060 (decoded from the tile ID)
- **Used in:** Lines 5070-8090 for tile revealing

## Flood fill

The board holds pending work in bit 6 of each tile. The four summary bytes in `NB%` locate groups with pending tiles. The 8085 routine returns the largest pending tile ID and clears that tile’s pending bit. BASIC checks for a mine, sets the reveal bit on a safe tile, updates the remaining count and prints the glyph.

### `FC%`
- **Type:** Integer
- **Purpose:** Flag Count - counts flags around a revealed cell (for chord reveal)
- **Range:** 0 to 8
- **Set in:** Line 17020
- **Used in:** Line 17050 (chord validation)

### `R%`
- **Type:** Integer
- **Purpose:** Reserved/unused (initialized in line 17020)
- **Current Status:** Not actively used

## Mine Generation

### `SE`
- **Type:** Float
- **Purpose:** Random seed from current time
- **Calculation:** `-10000 - 3600*hours - 60*minutes - seconds`
- **Range:** −10,000 through −96,399
- **Set in:** Line 4020
- **Used in:** Line 4030 for RND initialization

### `TM$`
- **Type:** String
- **Purpose:** One `TIME$` reading in `HH:MM:SS` format for the first-reveal seed. Also holds the current encoded machine-code chunk during loading.
- **Used in:** Lines 4020 and 56200

### `DU`
- **Type:** Float
- **Purpose:** Dummy variable for RND seeding
- **Used in:** Line 4030-4040

### `I%`
- Holds the destination address while loading or relocating a routine.

### `I2%`
- **Type:** Integer
- **Purpose:** RAM address for writing each bootstrap decoder byte
- **Used in:** Line 56510

### `J%`
- **Type:** Integer
- **Purpose:** Number of eligible positions after first-click protection
- **Range:** 247, 250 or 252 depending on the opening
- **Used in:** Lines 4018 and 4060

### Packed board temporaries

- `BP%` is the current board base address, `BA%` is the tile address, and `ST%` is the byte read from it.
- `TI%` is the tile ID. `C%` holds the popped tile's count and `CC%` holds the chord target's count.
- Lines 95 and 15110 initialize the scalars needed by board operations and the quit prompt so creating them later cannot shift BASIC arrays while an address is cached.

## Arrays

### `S%(127)`
- **Type:** Integer array providing 256 contiguous bytes, one per tile.
- **Address:** `VARPTR(S%(0)) + 32*y + x`.
- **Masks:** 15 for the count, 16 for a mine, 32 for a flag, 64 for a queued reveal, and 128 for a revealed tile.
- **Count:** Safe tiles store 0–8. The adjacency routine also counts a mine's contribution to its own tile, so a mine tile may have a count of 9.
- **First click:** The placement routine skips the protected rows’ excluded columns when mapping ranks. Bit 64 is reserved for pending reveals.
- **Display:** Covered, flagged, blank, and numbered characters are derived from the byte.

### `NB%(124)`

- Element 0 holds the next tile ID or −1 when empty. Element 1 is the board base and elements 2 and 3 hold clipped X and Y bounds.
- Elements 4 and 5 hold the four-byte bitmap. Bit `i` tracks tile IDs `8*i` through `8*i+7`, least significant bit first within each byte.
- Element 6 starts the 209-byte 8085 routine, followed by 29 relocation bytes. BASIC relocates it at line 8030 whenever the board address changes. The two arrays move together when BASIC allocates scalars.
- With A=1 the routine marks eligible neighbors before selecting a tile. With A=0 it selects from existing pending work. The latter call occurs only with a nonempty bitmap. A successful chord uses the same expansion path as a blank reveal.

### `XY%(55)`
- **Type:** Integer Array
- **Size:** 56 elements
- **Declared:** Line 56510
- **Purpose:** Parameters and 8085 code for calculating tile bounds, relocating jumps and decoding strings
- **Layout:**
  - `XY%(0)` / byte 0: X coordinate (input)
  - `XY%(0)+1` / byte 1: Y coordinate (input)
  - `XY%(1)` / bytes 2-3: X lower/upper bounds (output)
  - `XY%(2)` / bytes 4-5: Y lower/upper bounds (output)
  - `XY%(3)` through `XY%(21)` hold the 38-byte bounds routine.
  - `XY%(22)` through `XY%(37)` hold the 32-byte relocator. Element 37 holds its loop destination.
  - `XY%(38)` through `XY%(55)` hold the 35-byte decoder and one padding byte. Element 43 holds the output address and element 54 holds the loop destination.

### `TS%(113)`
- The 228-byte payload contains five parameter words, 184 bytes of code starting at element 5, 33 relocation bytes and one padding byte.
- Placement uses element 0 for the board address, element 1 for the inclusive Floyd bound, and elements 2–4 for the first excluded tile ID, width and height. Line 4065 passes a rank from 0 through the bound in A. The routine advances the bound after placing each mine.
- Loss uses A = 255. Element 1 holds the previous mine ID, initially 255 so the first scan starts at zero. Element 2 holds the display stride and element 3 receives the screen offset for BASIC. Call once per mine.

### `ME$(6)`
- **Type:** String Array
- **Size:** 7 elements (indices 0-6)
- **Declared:** Line 16077
- **Purpose:** Game end messages
- **Values (line 16078):**
  - `ME$(0)` = "     YOU"
  - `ME$(1)` = "   LOSE!" (changed to "    WIN!" on victory)
  - `ME$(2)` = "        " (blank line)
  - `ME$(3)` = "    Play"
  - `ME$(4)` = "  Again?"
  - `ME$(5)` = "   (Y/N)"
  - `ME$(6)` = "        " (blank line)

## Display & UI Variables

### `VE$`
- **Type:** String
- **Purpose:** Version string
- **Value:** Set on line 1 of [the BASIC source](../src/TSWEEP.DO), which also supplies the version for release builds.
- **Used in:** Line 14040 (title screen)

### `CN$`
- **Type:** String
- **Purpose:** Cursor Normal - escape sequence for cursor display
- **Value:** CHR$(27)+CHR$(80)
- **Set in:** Line 14100
- **Used in:** Line 3005 (cursor blink on)

### `CF$`
- **Type:** String
- **Purpose:** Cursor Flash - escape sequence for cursor flash state
- **Value:** CHR$(27)+CHR$(81)
- **Set in:** Line 14100
- **Used in:** Line 3005 (cursor blink off), 24000 (restore)

### `S$`
- **Type:** String
- **Purpose:** Input string for keyboard handling
- **Value:** "Q"+CHR$(28)+CHR$(29)+CHR$(31)+CHR$(30)+CHR$(70)+CHR$(102)+CHR$(32)+CHR$(13)+"WwAaSsDdHh"
- **Encoding:**
  - Position 1: 'Q' (unused placeholder)
  - Position 2-5: Arrow keys (→←↓↑)
  - Position 6-7: 'F', 'f' (flag)
  - Position 8-9: Space, Enter (reveal)
  - Position 10-17: W,w,A,a,S,s,D,d (WASD movement)
  - Position 18-19: H,h (help)
- **Used in:** Line 3020 (INSTR for input routing)

### `HP%`
- Set to 1 while Help covers the upper-left 40×8 cells. Cancelling F8 redraws the overlay when this flag is set.

### `LS$` and `RR%(32)`
- Lines 18000–18040 use one 32-character string for all rows. `TY%` sets the first row to restore, either 0 for Help or 7 for bottom-row repair.
- `RR%(0)` points to the packed row. `RR%(1)` points to the string descriptor. The [row formatter](../assembly_subroutines/BOARD_ROW.8085.ASM) starts at element 2 and occupies 50 bytes followed by 11 relocation bytes and one padding byte.
- BASIC prints the formatted string at column 8. The formatter reads only the requested row and never writes screen memory.

### `A$`
- **Type:** String
- **Purpose:** General input buffer
- **Used in:** Yes/no prompts (lines 20000-20040)

### `YN%`
- **Type:** Integer
- **Purpose:** Yes/No response flag
- **Values:** `1` = Yes, `0` = No
- **Set in:** Lines 20020, 20030
- **Used in:** Lines 12270, 23000

## Hardware Detection

### `LD%`
- **Type:** Integer
- **Purpose:** LCD Display type flag
- **Values:**
  - `0` = Model 100/102 (limited display)
  - `1` = Model 200 or DVI (enhanced display)
- **Set in:** Line 100
- **Used in:** Lines 3010 and 21010 restrict LCD corruption checks to the 40×8 internal display. All devices use the same Help drawing and restoration routines.

## Assembly Code Management

### `A%`
- **Type:** Integer
- **Purpose:** One bootstrap byte while loading the decoder, or the offset to a routine's relocation table
- **Used in:** Lines 4040, 8030, 12000, 18000, 55100 and 56510
- **Range:** 0-255 (single byte values)

## Special Values & Constants

### ASCII/Character Codes Used
- `32` = Space (blank revealed cell)
- `42` = '*' (mine character)
- `48-56` = '0'-'8' (mine count digits)
- `239` = CHR$(239) (unflagged cell)
- `255` = CHR$(255) (flagged cell)

### Screen Memory Addresses
- `FE00H` (65024) = LCD screen memory start

### Hardware Detection Memory Locations
- `PEEK(1)` = Model detection (51=M100, 167=M102, 171=M200)
- `PEEK(63035)` = M100/102 display mode
- `PEEK(63036)` = M100/102 column width
- `PEEK(61191)` = M200 column width
- `PEEK(65307)` = H in the bottom-left Help label
- `PEEK(65343)` = Help screen state

## Variable Naming Conventions

- **`%` suffix:** Integer type
- **`$` suffix:** String type
- **No suffix:** Float/double type
- **Uppercase:** Persistent game state
- **Mixed case:** Temporary/loop variables
- **Trailing `%`:** Most variables are integers for performance

## Memory Optimization Notes

1. **Integer Usage:** Nearly all variables use `%` (integer) suffix for faster arithmetic on 8085 CPU
2. **Array Reuse:** Assembly code stored in same arrays as parameters (XY%, TS%, NB%)
3. **Flood fill** uses one summary bit per eight tiles. Help and flood fill both leave ALTLCD unused.
4. **String Minimization:** Strings avoided in loops; CHR$ arithmetic preferred over string operations
