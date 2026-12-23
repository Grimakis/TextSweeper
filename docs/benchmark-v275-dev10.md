# Model 100 LCD benchmark, v2.7.5 to 3.0.0-dev.10

The first click finished sooner in all 124 pairs. Across the 96 additional preset games, the median paired speedup was 3.99×. Resident BASIC grew by 195–283 bytes for the four presets. It became smaller at 101 mines.

## Timing

Measurements below use 24 clock settings per preset, with equal weight for each preset. Times are median millions of emulated 8085 cycles. The change column is the median of the individual paired percentage changes, so it can differ from the ratio of the two displayed medians.

| Interval | v2.7.5 | dev.10 | Paired change |
|---|---:|---:|---:|
| RUN to title | 6.64 | 4.48 | −32.5% |
| Title through difficulty selection to playable board | 5.04 | 6.16 | +22.4% |
| RUN to playable board | 11.68 | 10.64 | −8.9% |
| First-click setup including placement and adjacency | 26.84 | 3.27 | −87.8% |
| Reveal and draw | 20.63 | 8.29 | −56.7% |
| First Space on board to next keyboard poll | 47.38 | 11.62 | −75.0% |
| RUN through first opening | 59.05 | 22.27 | −61.2% |

| Preset | v2.7.5 first click | dev.10 first click | Paired change |
|---|---:|---:|---:|
| Easy | 58.53 | 18.47 | −68.1% |
| Medium | 44.58 | 8.78 | −79.7% |
| Hard | 44.53 | 10.02 | −77.1% |
| Classic | 48.15 | 13.12 | −71.9% |

Each pair has the same clock and starting square (16, 3), using zero-based coordinates. The changed seed and sampling algorithm produce different minefields. Dev.10 opened 8.9% more tiles in total across these 96 pairs. Reveal alone took longer in 18 cases, while reveal cycles per opened tile fell in all 96 (median −58.8%). Per-tile cost includes fixed overhead and depends on the mix of blank and numbered tiles.

The separate 26-case standard suite covers the four presets at six clocks and custom counts of 10 and 217. Median first-click cycles fell 77.3% and mine-hit-to-replay cycles fell 23.2%. The two extra custom cases check the memory crossover. Across all 124 pairs, first-click savings ranged from 16.3% to 91.6% with a median of 75.7%.

## RAM after the opening

| Mines | v2.7.5 board, pool and mine list | v2.7.5 resident | dev.10 resident | Difference |
|---|---:|---:|---:|---:|
| 10 | 2,118 | 7,832 | 8,195 | +363 |
| 30 (Easy) | 2,198 | 7,912 | 8,195 | +283 |
| 36 (Classic) | 2,222 | 7,936 | 8,195 | +259 |
| 46 (Medium) | 2,262 | 7,976 | 8,195 | +219 |
| 52 (Hard) | 2,286 | 8,000 | 8,195 | +195 |
| 100 | 2,478 | 8,192 | 8,195 | +3 |
| 101 | 2,482 | 8,196 | 8,195 | −1 |
| 217 | 2,946 | 8,660 | 8,195 | −465 |

All sizes are bytes. The board payload fell from 1,536 to 256. The CSV board_arrays field includes the headers of S%, MA% and MI% where present. Dev.10 needs only S% (264 bytes) plus four bitmap bytes in NB%. The larger program and assembly work arrays offset these savings. The tokenized file grew from 5,368 to 6,827 bytes, including the current build's two-byte end link.

Resident size spans program start through array end at the first post-opening keyboard poll, including the bitmap and assembly arrays. It excludes the string heap, CPU stack and reserved ALTLCD space. The old reveal stack occupied part of ALTLCD. This measurement does not count that reserved space as reclaimed BASIC RAM or estimate peak memory.

## Reproduction

Use the [ROM runner and build instructions](../tools/README.md#run-model-100-regression-tests) with the [published release](https://github.com/Grimakis/TextSweeper/releases/tag/v2.7.5) and checkpoint `81b4ad7`. Place each packed DO beside the matching BA. Both release hashes matched the tools guide. The dev.10 BA SHA-256 was `41bf3ad695b083210d0c3cf997e92b4f497d3b8d84b88f7f193cf86918774931`.

```sh
python3 -B tests/benchmark_release.py "$work/model100-rom" "$rom" \
  "$release/TSWEEP.DO" "$candidate/TSWEEP.DO" --extended > results.csv
```

[Raw results](benchmark-v275-dev10.csv) contain cycles, tile counts and bytes for each build. The driver validates the first-click exclusion, mine counts, adjacency, flood and displayed tiles independently. It checks the historical three clock reads and the current single read. Loading the program and human input delays are excluded. The click interval includes keyboard dispatch before the BASIC setup handler, so setup and reveal do not sum exactly to the click total. Each standard loss test replays the opening and moves to a mine before timing the hit.
