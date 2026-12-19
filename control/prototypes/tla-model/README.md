# PROTOTYPE: a TLA+ model of what track is kept for a train

Throwaway, for rails49/rails49#2168. Never merged.

- `KeptTrack.tla`: the model. The world moves trains over cells. The
  dispatcher sees sensor readings and keeps or opens pieces of track. The
  properties at the end are 1, 2, 3 and part of 7 of #2166.
- `check.sh`: runs TLC once for each case below.
- `trace.py`: prints the run in a TLC log one line a step.

## Run

Needs Java 11 or later and `tla2tools.jar`, release v1.7.4 of
`github.com/tlaplus/tlaplus`.

    TLA2TOOLS=/path/to/tla2tools.jar OUT=/tmp/tlc ./check.sh
    python3 trace.py /tmp/tlc/today-long/tlc.log

## The track

A straight line. In the base case a block is 3 cells and a transit 1: block 1
is cells 1-3, the transit cell 4, block 2 cells 5-7. A sensor is the first and
the last cell of a block, named by its cell. Pieces count blocks and transits
together: piece 1 is block 1, piece 2 the first transit, piece 3 block 2.

Train lengths 1, 2, 3, 5 and 9 cells: shorter than the gap between two
sensors, longer than the gap and shorter than a block, as long as a block,
longer than one block, longer than two.

## Cases

Run on 2026-12-19, TLC 2.19, Java 25, 12 cores. Seconds include starting Java.

| Case | What differs from the base | TLC found | States | Seconds |
| --- | --- | --- | --- | --- |
| `one-train` | one train, 5 blocks, 5 lengths, reversals, no stray | no error | 1,814 | 2 |
| `one-train-stray` | one stray, never on the sensor a nose is due at next | no error | 67,671 | 7 |
| `two-trains` | two trains of 1, 3 or 5 cells, 4 blocks | no error | 117,250 | 10 |
| `long-transit` | a transit of 3 cells | `OpensInTime` fails | 1,090 | 1 |
| `stray-on-far` | a stray may stand on the far sensor a nose is due at next | property 1 fails | 16,907 | 2 |
| `stray-anywhere` | a stray may stand on any sensor | property 1 fails | 8,213 | 2 |
| `no-rule-1` | rule 1 deleted, one stray | property 1 fails | 2,252 | 2 |
| `no-rule-2` | rule 2 deleted | property 1 fails | 231 | 1 |
| `no-rule-3` | rule 3 deleted, one stray | property 1 fails | 5,111 | 1 |
| `today` | today's records with the `at_far` drop, lengths 1 to 3 | property 3 fails | 633 | 2 |
| `today-long` | the same, a train as long as its block | property 3 fails | 226 | 1 |
| `today-no-drop` | today's records without the drop | no error | 605 | 1 |
| `big` | two trains, 5 lengths, 5 blocks, one stray | stopped after 10 min | over 6,200,000 | over 600 |

All but `big`, with 4 workers: 45 s.

## Not in the model

- Properties 4, 6, 8, 9, 10 and 11. Property 5 is a condition of `Grant` and
  is not checked.
- Points, conflicting transits, a loop, a join, a split, a cancel, a move taken
  back, a placement, a removal, `unknown` readings, running without sensors.
- The records rule is today's `Following` records without the check of the
  order of readings. It is run with no stray and no reversal.
