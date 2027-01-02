# How near it is

## Hitachi's own 5.x
Panzer Dragoon (March 1995) contains Sega's library SBL. SBL's source is on the June 1995 disc and its object code is in the game, so the two can be compared without guessing at C.
Sega's makefiles give the options: `/CP=76 /OP=1 /SP` (SH-2, optimised, for speed).

`GFS_TRN.C`, 41 routines, mean likeness to the game's instructions:

| | `-speed` | `-size` | `-nospeed` |
|---|---|---|---|
| 5.0 Release 10 | 0.746 | 0.795 | 0.772 |
| 5.0 Release 26 | 0.777 | 0.767 | 0.798 |
| 5.0 Release 31 | 0.774 | 0.768 | 0.798 |
| 5.1 Release 01 | 0.766 | 0.764 | 0.795 |

Only the smallest routines come out the same. The rest differ in ways the C can't change:
- the game keeps `bt L / bra D / nop / L:`, 5.x makes it `bf D`
- other instructions go between the register saves, in another order
- 5.x keeps values in registers that the game reads again (`mov r4,r14` and `r13 = 0`, against one register)
- a tested value goes to `r0` in the game, to `r2` or `r3` in 5.x

So a routine can't be proved right with 5.x. SBL's source is the test for any other compiler: the right one gives the GFS
part of `1ST_READ.PRG`, `0603333C` to about `06039340`, byte for byte: `tools/shctest.py`.

## The rebuilt compiler, rule by rule
`tools/shcfit.py` compiles every file of SBL's source that has a module in the libraries of the June 1995 disc, 509 routines, with
the options of Sega's makefiles (`-speed`, `-nospeed`, or neither: `-nospeed` then), and compares each with Sega's. Likeness is
weighted by length. "Same code": the bytes can still differ, where a literal is as far away as the routines after it are long.

| Settings | Likeness | Same code | Same bytes |
|---|---|---|---|
| `ASM_READY_WAVES`, `SWITCH_ARCADE_BRANCH`, `GEN_TST_R0`, `GEN_OLD_RANK` | 0.470 | 45 | 30 |
| and `ASM_OLD_ISSUE=119` | 0.495 | 62 | 31 |
| the choice of registers, older jumps, each routine compared at its exact address | 0.593 | 160 | 38 |
| constants at the entry, one peephole pass less, conversions kept, signed masks | 0.631 | 167 | 39 |
| and seven of the arcade's rules | 0.641 | 170 | 41 |
| and `stc`/`ldc` blocks as they are, copies out of r0 | 0.646 | 181 | 41 |
| and masks in registers, slots not filled from behind the `if`, constants before r0 | 0.653 | 186 | 44 |
| the same with likeness measured as the longest common subsequence (see below) | 0.672 | 186 | 44 |
| + extensions kept, values read and stored through r0, bit fields by the library, their constants in registers, `a - b` left first | 0.746 | 206 | 49 |
| + passes left out, `switch` with its comparisons behind the cases | 0.831 | 231 | - |
| + `bra` blocks in the scheduler, equal tails, endless loops, multiplication, registers taking turns, values read again | 0.869 | 312 | 57 |
| + where the constants are written (all of `FIT` in `shcfit.py`) | 0.870 | 323 | 223 |
| + what the game's own C showed (below) | 0.878 | 333 | 235 |
| + tables, array elements, struct copies, loops that count down | 0.885 | 350 | 247 |
| + the scheduler's kept blocks and shifts, the sizes that place the constants solved for | 0.885 | 354 | 247 |
| + loads through `@(r0,rn)` | 0.885 | 351 | 247 |
| + a store or load that goes first where the rest would wait for the last result | 0.886 | 354 | 248 |
| + constants put into bit fields by their byte | 0.887 | 356 | 251 |
| + jumps to a jump that stands alone (`GFS_Fread` gets shorter, and the constants of five behind it move) | 0.887 | 357 | 247 |
| + numbers that are written once among the constants, and the limit of 464 (`SCL_SetColMixMode` 0.32 to the byte) | 0.888 | 358 | 248 |
| + a copy from memory to memory, and an array written through a pointer in memory; `do` loops of known rounds | 0.888 | 359 | 249 |
| + rules since then from the game, the last of them: no narrower operation below a conversion | 0.890 | 361 | 251 |
| + the game's rules up to January 2027 | 0.897 | 368 | 264 |
| + five from Sega's own programs (below) | 0.898 | 369 | 266 |
| + counters narrower than an int aren't counted | 0.898 | 371 | 270 |

The row "loads through `@(r0,rn)`" has 3 fewer because it's counted better: since then "same code" also wants every jump to go to the same instruction. The rows
above may each be a few too high; "same bytes" never was.

Part of the third step is better measuring, not a better compiler: literals are now recognised over a whole module.

**5.0 can't match the game with its own settings alone.** But the difference is made of rules that repeat, so the rebuilt compiler is
being changed into the older one, a rule at a time. Rules of our own are in `shcbuild.py` and off unless asked for.

**Likeness** is 2 x the longest common subsequence of instructions / the length of both. Until December 2026 it was `difflib`'s `ratio()`, which takes
the longest run first and can halve the score of a routine for one block that moved. It judged two of the rules above wrongly.

## Sega's own programs
The same disc has Sega's sample programs of December 1994, source and finished program, all built with `-speed` as games were. `tools/sdkfit.py` compares 232 routines of them,
32,153 instructions (`SEGA_SDK=` the folder `SATURN/SBL/HITACHI`; five source files don't compile or aren't found yet). The C is certain here, so what differs is the compiler.

| | Likeness | Same code |
|---|---|---|
| 5.0 as it is | 0.536 | 10 |
| the game's settings before these programs were used | 0.903 | 104 |
| + equal masks kept, 0 in an unsigned loop's first test, r3 for `x->m &= n`, no memory behind an `if`, the scheduler free behind `ldc` | 0.912 | 117 |
| + counters narrower than an int aren't counted | 0.937 | 125 |

None of them cost the game anything; the five brought one routine to the byte.

## A game
Panzer Dragoon's main program, 591 routines written in C so far: 435 have the game's code, 321 of them to the byte (January 2027). All its programs together: 2,222 routines in C,
1,570 with the game's code, 1,159 to the byte. Most of those that come right at once with a new rule differed in where constants had landed: their C was already done.
