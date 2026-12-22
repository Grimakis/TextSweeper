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
- **Initial Value:** `256 - MN%` (total cells minus mines)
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

### `YO%`
- **Type:** Integer
- **Purpose:** Y Offset - number of columns per row (screen width)
- **Values:** `40` (40-column mode) or `80` (80-column mode)
- **Set in:** Lines 100, 115
- **Used in:** PRINT @ position calculations: `Y*YO%+X`

### `PO%`
- **Type:** Integer
- **Purpose:** Pane Offset - offset for right pane display
- **Values:** `320` (40-col), `640` (40-col alt), `1280` (80-col)
- **Set in:** Lines 110, 115
- **Used in:** Help screen positioning (line 30000 series)

### `AL%`
- **Type:** Integer (negative)
- **Purpose:** ALTLCD buffer start address
- **Values:** `-832` (Model 100/102) or `-2128` (Model 200)
- **Set in:** Line 10
- **Used in:** Stack operations for flood-fill, screen buffering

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

### `C`
- **Type:** Floating point
- **Purpose:** Adjacent mine count for the current safe cell, or mine-list index during the loss display
- **Range:** 0 to 8 for a safe cell, 0 to `MN%-1` during the loss display
- **Set in:** Line 6010
- **Used in:** Lines 7160-7170 for display

### `TX%`, `TY%`
- **Type:** Integer
- **Purpose:** Temporary X/Y coordinates in loops
- **Range:** TX%: 0-31, TY%: 0-7
- **Used in:** Boundary iteration, adjacency calculation

### `CX%`, `CY%`
- **Type:** Integer
- **Purpose:** Current X/Y from stack during flood-fill
- **Range:** CX%: 0-31, CY%: 0-7
- **Set in:** Line 5060 (popped from stack)
- **Used in:** Lines 5070-8090 for tile revealing

## Stack & Flood-Fill

### `W%`
- **Type:** Integer
- **Purpose:** Stack pointer (write offset into ALTLCD buffer)
- **Range:** 0 to ~512 (grows by 2 per push)
- **Operations:**
  - **Push:** Store the tile ID at `AL%+W%`, then increment `W%`.
  - **Pop:** Decrement `W%` and read the tile ID from `AL%+W%`.
  - Each tile uses one byte. The 320-byte Model 100/102 buffer can hold all 256 tiles.
- **Used in:** Lines 5010, 5060, 7300, 8070, 8160, 17020, 17035, 17050

### `FC%`
- **Type:** Integer
- **Purpose:** Flag Count - counts flags around a revealed cell (for chord reveal)
- **Range:** 0 to 8
- **Set in:** Line 17020
- **Used in:** Line 17040 (chord validation)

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
- **Type:** Integer
- **Purpose:** Zero-based rank among eligible mine positions. Also holds the destination address while loading or relocating a routine.
- **Used in:** The selector call, the loader and the relocator

### `I2%`
- **Type:** Integer
- **Purpose:** RAM address for writing each bootstrap decoder byte
- **Used in:** Line 56510

### `J%`
- **Type:** Integer
- **Purpose:** Count of excluded or used mine positions
- **Range:** Starts at 4–9 depending on the first-click location and grows by one per mine
- **Used in:** Lines 4016–4017 and 4065

### Packed board temporaries

- `BP%` is the current board or list base address, `BA%` is the tile address, and `ST%` is the byte read from it.
- `TI%` is the tile ID. `C%` holds the popped tile's count and `CC%` holds the chord target's count.
- Line 15110 initializes the scalars needed by board operations and the quit prompt so creating them later cannot shift BASIC arrays while an address is cached.

## Arrays

### `AC%(54)`
- **Type:** Integer array with 110 bytes of payload
- **Layout:** Element 0 points to `S%(0)` and element 1 points to `MI%(0)`. The 90-byte adjacency routine starts at element 2, followed by a 15-byte relocation table and one padding byte.
- **Lifetime:** Loaded at difficulty selection and relocated on the first reveal. The routine increments only the count portion of each tile and preserves the state flags.

### `S%(127)`
- **Type:** Integer array providing 256 contiguous bytes, one per tile.
- **Address:** `VARPTR(S%(0)) + 32*y + x`.
- **Masks:** 15 for the count, 16 for a mine, 32 for a flag, 64 for a queued reveal, and 128 for a revealed tile.
- **Count:** Safe tiles store 0–8. The adjacency routine also counts a mine's contribution to its own tile, so a mine tile may have a count of 9.
- **First click:** Bit 64 temporarily protects the clipped opening footprint during mine placement. Line 4220 clears this temporary protection and preserves flags before reveal starts.
- **Display:** Covered, flagged, blank, and numbered characters are derived from the byte.

### `MI%((MN%-1)\2)`
- **Type:** Integer array providing `MN%` bytes for tile IDs, rounded up to an even payload size.
- **Order:** The selector appends IDs in draw order. The count and loss routines read only the first `MN%` bytes.
- **Coordinates:** `x = id AND 31` and `y = id \ 32`.

### `NB%(48)`

- BASIC passes the next free ALTLCD address in element 0, the board base in element 1 and the clipped X and Y bounds in elements 2 and 3. The routine advances element 0 by one byte per push. BASIC subtracts `AL%` to recover the new stack depth.
- Element 4 starts the 80-byte neighbor routine, followed by nine relocation bytes and one padding byte. The board and code arrays move together when BASIC creates scalars. Line 8030 uses a change in the board address to trigger relocation on the first expansion or after a move.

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

### `TS%(24)`
- **Type:** Integer array with 50 bytes of payload.
- **Layout:** Element 0 points to the packed board, element 1 holds the next write address in the mine list, and element 2 starts the 39-byte selector. The seven-byte relocation table follows.
- **Use:** Line 4066 calls the selector once for each mine. The selector scans the board in row-major order and skips tiles with a mine or temporary protection bit.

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

### `H$`
- **Type:** String
- **Purpose:** Help text displayed in right pane
- **Values:** "  [H]elp" (Model 100/102) or "        " (Model 200/DVI)
- **Set in:** Lines 100, 120
- **Used in:** Line 17300

### `LS$`
- **Type:** String
- **Purpose:** Line String - buffer for redrawing bottom row
- **Used in:** Lines 18000-18040
- **Built:** Concatenates 32 characters for row 7

### `T%`
- **Type:** Integer
- **Purpose:** Temporary character code for display
- **Used in:** Lines 18010–18040. Revealed tiles use the count in the packed board byte.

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
- **Set in:** Lines 100, 120
- **Used in:** Feature detection (help screen availability, etc.)

## Assembly Code Management

### `A%`
- **Type:** Integer
- **Purpose:** One bootstrap byte while loading the decoder, or the offset to a routine's relocation table
- **Used in:** Lines 4040, 4600, 55100 and 56510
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
- `63211` = LCD_TO_ALTLCD assembly routine
- `63231` = ALTLCD_PRINT assembly routine

### Hardware Detection Memory Locations
- `PEEK(1)` = Model detection (51=M100, 167=M102, 171=M200)
- `PEEK(63035)` = M100/102 display mode
- `PEEK(61190)` = M200 display mode
- `PEEK(63036)` = M100/102 column width
- `PEEK(61191)` = M200 column width
- `PEEK(65339)` = Keyboard buffer check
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
2. **Array Reuse:** Assembly code stored in same arrays as parameters (XY%, TS%, AC%)
3. **Stack in ALTLCD:** Reuses screen buffer memory for flood-fill stack to save RAM
4. **String Minimization:** Strings avoided in loops; CHR$ arithmetic preferred over string operations
