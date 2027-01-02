# What the compiler of 1994 did differently

SHC 5.0 Release 26 (1998) is the base. Each rule below makes it behave like the older one in one respect. A rule is a setting, read from the
environment; without its setting nothing changes. `tools/profiles.py` has the set that fits best, and the comments in `tools/shcbuild.py` say what each
value of a setting does. Most values are sums: 3 is 1 and 2.

## How a rule is found
1. Take code whose source is known. For the Saturn that is Sega's own library: source and Hitachi's output are on the same developer disc.
2. Compile it, and look at the routines that differ in one or two places only: `python tools/shcfit.py @` lists them, `python tools/shcfit.py NAME` shows one.
3. Find the smallest C that shows the difference, with `tools/shc.py`.
4. Count both forms in the whole game or library. A real rule has 0 of one form, or nearly: 5.0 reads a table by `mov.l =table,r0 / mov.w @(r0,r4),r4`,
   and Panzer Dragoon never does.
5. Find the place in the compiler, add a setting, and measure everything again. It stays if routines are gained and none is lost
   (`python tools/shcfit.py try GEN_OLD_INDEX=0`).

A rule that helps one routine and harms two is the wrong rule: the cause is elsewhere.

## The rules
From Sega's library:
- **The scheduler** (`ASM_READY_WAVES=1`, `ASM_OLD_ISSUE=27691510`, `ASM_OLD_WINDOW=32`, `ASM_OLD_FULL=11`, `ASM_OLD_RESULT=995`, `ASM_MULWAIT=3`,
  `ASM_OLD_KEEP=6`). `shcfit.py order` takes the blocks that have the same instructions as
  Sega's: 1274 of 1367 are in the same order. Those looked at come to the scheduler in another order. The rules:
  - at an address divisible by 4 anything may come, at the others no access to memory; so a routine must be compared where the
    library has it, modulo 4. 5.0 wants an access to memory at the first
  - what an instruction sets free waits for the next round
  - a load from the literal pool is an access to memory and stays behind a store. 5.0 has an exception for it
  - the comparison before `bt` or `bf` stays last, and so does `dt` (131072 of `ASM_OLD_ISSUE`): 17 of 17 in the game's C
  - a block that runs into a label, or ends in `jmp` or `bra`, is left as it is
    from its last comparison or shift on (`ASM_OLD_KEEP=6`); what stands before that is scheduled. Without one, all of it stays
  - what a shift makes isn't used by the next instruction if there is another one, as with a loaded register (3 of `ASM_OLD_RESULT`)
  - `add #n,r15` that frees the stack frame is taken for an access to memory (262144 of `ASM_OLD_ISSUE`)
  - a load through `@(r0,rn)` isn't taken for an access to memory, unless what went just before it was one, or a constant's load (2097152 of
    `ASM_OLD_ISSUE`): 10 places in the game, 3 the other way because of the exception, no change in the library
  - the load of a constant right before a load through `@(r0,rn)` delays the latter only within the same round of the scheduler; if it was the
    last of its round, it doesn't (8388608 of `ASM_OLD_ISSUE`)
  - a multiplication isn't an access to memory (32768 of `ASM_OLD_ISSUE`), though 5.0 takes it for one: two routines of the game, none the other way
  - behind a multiplication the next one, and `sts macl`, wait for one instruction and not for two; and when nothing else may come, what doesn't
    wait for the multiplier goes first (`ASM_MULWAIT=3`). `mul.l r2,r3 / mov.l @r9,r2 / sts macl,r3`, but `mul.l r2,r7 / mov r3,r4 / sts macl,r2 / mov.l @(4,r6),r3`
  - `movt rN / add #-1,rN / neg rN,rN`, a one-bit field compared with 1, counts as two instructions for where a line begins (16777216)
  - it sees 31 instructions at once, 5.0 sees 32
  - its addresses are the real ones, with the constants in between: 289 of 294 blocks agree. So a block's order also depends on where the
    constants before it went
  - so is a block with `stc` or `ldc` in it, as `set_imask` makes (10 more routines, none worse)
- **The choice of registers** (`GEN_TST_R0`, `GEN_OLD_RANK=3545`, `GEN_OLD_LEFT=1759`, `GEN_OLD_PICK=97951`): a tested value goes to r0; a scratch
  register that holds a known value is as good as an empty one; the left side of `a > b`, `a + b` and `a - b` gets its register first, and a product goes to the register of its left side; `*p` of
  a pointer variable is loaded into the register that held the address; the address of a call goes to r3 each time. The registers wanted for a value take turns as the others do, whatever they still hold
  (`GEN_OLD_RANK` 16 and 64). The spare register of a jump is picked as if none had been chosen before it (`GEN_OLD_JUMPREG=24320`).
- **After `table[i]`** the register that held the table's address isn't chosen again before the next call, if another will do (`GEN_OLD_TABLE=3`):
  `mov.l =table,r3 / ... / add r3,r4 / jsr @r2`. 24 of 24 in the game. An address that came from memory doesn't count: `r3` again, 49 of 49.
  For anything but the call's address it only gives way to `r2`: if that is no good either, the table's register is taken before `r1`.
  Only the register of the table's address, not the one with the index, even though the sum ends up there: `add r3,r2 / mov.b @r2,r2`.
  Not after `&table[i]` itself, a table at a fixed place with a plain variable as the index: `add r3,r4 / mov.l =fn,r3 / jsr @r3`, 27 of 27
  (`GEN_OLD_TABLE` 4).
  Open: after `round - n` in the arguments of one call the game avoids that register too, but after 73 other subtractions it doesn't.
- **Copying a struct** calls `_quick_mvn` or `_slow_mvn`, whatever its length. There is no `_quick_odd_mvn` or `_quick_evn_mvn` yet (`GEN_OLD_COPY=3`).
- **Jumps** (`XJUMP_OFF`, `PEP_OLD_JUMP=65445`): a jump to a jump stays, and so does `bt L / bra D / nop / L:`. Equal tails are merged, except those
  that return. A branch that leaves a loop through its `break` isn't shortened, nor one to a written `break` at the end of a `switch` (`PEP_OLD_THREAD=15`; the 8: nor the jump over an `else` that ends in front of such a `break`), and there is no jump to an empty `default`.
  So the last `case` shows how it was written: `if (x) { ... } break;` keeps `bt.s L / ... / L: bra end`; without the `break`, `bt.s` goes straight to the end and the last
  instruction goes into the slot; with the `break` inside the `if`, `bt.s` goes straight and only what ends inside goes by `L: bra end`. In the game's third episode nine routines show the last form.
  In a `switch`, the last comparison's `bt` goes when its case only jumps to what follows: `case 1: break;` at the end leaves `cmp/eq #1,r0` alone (256).
  A comparison whose case only jumps (`case 1: while (x) ...`) goes straight to where that jump leads, if the case before runs into it; if nothing
  runs into it, the jump stays and is jumped to (512). Three routines of the first episode came right and two nearer; nothing else changed,
  in the game's main program or in Sega's library.
  A jump that stands alone behind a label (`} else ...` around an `if` or a `switch`, the end of a loop) does send on the jumps and branches to that label
  that were read before it, and then their equal ends are merged further away (1024). Not inside a `switch`, not behind `bt L / bra D / nop / L:`
  (`if (...) break;` at the end of a loop keeps both jumps), and a `bt` or `bf` only as far as it reaches, 256 bytes. The first is the game's, the second
  Sega's library, where source and output are both known; `MEM_Free` came right by it. A `default` emptied by such a merge keeps its jump.
  Where several cases have nothing but the same jump (`case 0: break; case 6: break;`), their comparisons go straight to where it leads and the cases are gone; of
  the last, `cmp/eq #6,r0` alone is left, in the slot of the `bra` behind it (2048). `hit_0609A3A6`, `hit_06098128` and `hit_06092A6C` came right by it. A single such case beside others that do something
  goes the same way (32768): `case 0: break; case 6: x(); break;` is `cmp/eq #0,r0 / bt end / cmp/eq #6,r0 / bt x`, as in `hit_06098170`.
  `step_sound_track` of the title and the demos and `set_06011412` came right by it. Where the switch goes through a table, the jump stays.
  With two labels in front of that jump (two `if`s that end together), only the jumps to the nearer one are sent on, those to the farther one keep
  going to the jump (4096): six `hit_` routines of the game came right by it and four others, and seven more in the library have the same bytes.
  Inside a `switch` it is done after all where the label is the end of another `switch` in it (8192).
  A case of which the merging left nothing but a jump: its comparison goes straight to where that leads, and a jump to an empty `default` in front
  of it, or to the case itself, isn't changed (16384). So `bt` goes to the merged end and the last `bra` to the lone jump: 10 of 10 in the game, two in
  each of five programs.
- **Bytes and words at `@(d,rN)`** can be loaded to r0 only. They are copied to another register at once, 5.0 goes on in r0
  (`GEN_OLD_R0=103`), and a value isn't made in r0 because it will be stored there: `or r3,r2 / extu.w r2,r2 / mov r2,r0 / mov.w r0,@(2,r14)`.
- **Extensions** (`GEN_OLD_EXT=7`): chars and shorts are extended before they are compared or tested, and so is an int put into one, before
  it is stored. 5.0 leaves out all of these. One is dropped after all: that of r0 when r0 gets a constant next (`PEP_OLD_EXT=64`).
  And that of any other register if it gets a local variable next, or, where a char was stored, a constant below -128 (`PEP_OLD_EXT=19456`; the library
  has no case): `mov.b r5,@(r0,r4) / mov.w =f600,r3`, but `exts.b r9,r3 / mov.b r3,@(r0,r14) / mov #-78,r3` and `exts.w r5,r2 / mov.w r2,@(r0,r14) / mov.w =ce00,r2`.
  Not every constant counts: with one that r0 gets from the pool (`mov.w =0080,r0`, 4096), or with an address or a constant of 32 bits that another
  register gets (8192), the extension stays. `exts.w r13,r2 / .. / mov.w r2,@(r0,r14) / mov.l =FFEBB000,r2` has it, before `mov.w =F600,r3` it is
  gone. Found in four routines of the fourth episode; the library has no case.
- **A 0 used twice in a block** (`MDL_OLD_ZERO=1`) isn't kept in a register if the first use stands inside braces that end before the second:
  after a macro in braces with `s->side = 0;`, `t->routine = 0;` loads a 0 of its own. The other way round, `t->routine = 0;` and then the macro, both
  get the one register, and so they do without the braces. From two routines of the game, and none loses by it; the library has no case.
- **A loop whose rounds were counted needs no test in front** (`MDL_OLD_RUNS=1`). 5.0 forgets the count when it turns `i < 4` into a comparison of a
  pointer to a named table with the table's end, and then writes `cmp/hs / bt` before the loop. The game has that nowhere. `for (i = 0; i < 4; i++)`
  over `extern struct { void *list; } lists[4]` came right by it, and a loop that counts down keeps its jump to the test.
- **Rounds written out**: a loop with nine statements or fewer three times if its rounds can be divided by three, else twice if they are even: that is
  5.0's rule and the game's. With more statements 5.0 writes it out four times, and a second loop for the rounds that are left over. The old one does so
  only if nothing is left over (`MDL_OLD_FOUR` 1): `break_06097DFC` of the second episode has five rounds of sixteen statements, written once.
  Where the number of rounds is known it is never written out four times at all (2): `show_06096848`, and eight loops of `jointed.c`. The setting is 3.
- **What is written out completely is no loop any more** (`MDL_OLD_ONCE=2`): after three rounds are written out of three, 5.0 notes that one round is left,
  then builds its tables of loops anew, which forgets it, and the test and the jump to it stay. The old one takes them away, so the counter's values come in as
  constants: `for (k = 1; k < 4; k++)` over a table of pointers loads 4, 8 and 12 (`step_060A2F34`, .83 without and .90 with it). There isn't one loop in
  the whole game that runs once after being written out. A `goto` elsewhere in the routine, such as the one an inlined `return` becomes, makes no difference.
- **Only loops with an `int` or `long` counter are written out** (`MDL_OLD_COUNT=15`: 1 unsigned short, 2 short, 4 unsigned char, 8 char): with a narrower one the old compiler
  doesn't count the rounds. So a loop of six short statements and eight rounds that stands there once had such a counter. From Sega's own programs, whose counters are often
  `Uint16`: .912 to .937 of their code; four more of the library's routines to the byte. One loop of Panzer Dragoon's C has such a counter so far, and it isn't written out either way.
- **`do ... while` is written out too** (`MDL_OLD_DO=1`). 5.0 has the code for it but never gets there: it looks for a loop's start value at the test, where
  a `do` shows only its step. The old one counted those rounds as well, and wrote the loop out two or three times by the rule above, not four times, and
  not if the counter is a `short`. It is how a loop without a jump to its test is told from a `for`: `i = 9; do { ... } while (--i >= 0);` is written
  twice with no `bra` in front, `for (i = 9; i >= 0; i--)` twice with one. From `init_06097360`, exact by it, `init_06095720` and `end_0609605E` of
  the second episode; `clip_06026AA8` went from .51 to .81 and `lean_rider` from .45 to .65. `find_hit_a` (12 rounds, an `if` inside) and
  `break_0601B748` (a `short`, 4 rounds) show the two limits. No routine that matched is lost.
- **Writing through a pointer that is in memory itself** (`GEN_OLD_INDEX` 64): in `p->at[0][1] = v` the pointer is loaded and
  the 4 added to it first, `mov.l @(4,r14),r3 / add #4,r3 / ... / mov.l r2,@r3`. 5.0 writes `mov.l r2,@(4,r3)`. Only for arrays, only in front of `=`, `+=` and their like: a
  structure's member, `p->a->y = v`, is written with the distance, and so is what is read. The game's second episode has it 13 times, in the routines
  that move lines of points, and its first never writes that way.
- **Copying from memory to memory** (`GEN_OLD_R0` 128): `*a = *b` never loads the value into the register that holds `b`, though it is
  free from then on: `mov.l @r15,r3 / mov.l @(36,r3),r1 / mov.l r1,@(12,r2)`. 5.0 does load it there where `b` is an array's element. In the game's
  main program and first two episodes the value goes to another register in all 196 places. Only for whole words, and not where one value is given to two places at
  once.
- **An element's address in a loop** (`MDL_OLD_IV` 2048, in the profile `panzer`) is stepped by itself only if the table has a name or a fixed address, as
  `places[i].at`. In `t->bodies[i]`, where a variable points to what holds the table, only `i * 4` is stepped, and added to the address each time. From
  `end_060977A8`, exact by it, `set_colours_06013FD8` and `lean_rider`; `draw_0609A838` and `add_06093D5C` have the other case. For the library it makes no
  difference in any routine that matches. Open: in `shade_corners` a routine's own array `turned[i]` is stepped, beside `s->corner[i]`, which isn't;
  5.0 works out its offset as a char, because the array has 24 bytes, and then doesn't step it.
  Where the variable points straight at the table, as `p` in `p[i][1]`, the address is stepped as well (4096): `clip_06026AA8`, .81 to .92 by it, and no
  other routine changes.
- **A table that a pointer in memory leads to**, `t->them[i]` with `Task **them` (`MDL_OLD_IV` 8192, 16384 and 32768, in the profile `panzer`): `i * 4` is stepped, in the
  loop's first block too, one value for each use, and each time the pointer is read again and the value added to it. The loop's test stays `i < 8`: only an
  address that is stepped can take the counter's place, a mere offset can't. 5.0 steps the whole address, or compares the offset with 32.
  All this is for a counter with a sign: for an `unsigned` one `i << 2` is worked out each time. `find_settings`, `choose_buttons` and
  `clear_0609162C` count without a sign and show it, and it tells the type of a counter from the code. `wave_06093EC8` (276 instructions), `set_colours_06013FD8`,
  `end_060967B2` and `break_060981C0` came right by it, and no routine was lost.
- **Offsets that fit in a char** (`MDL_OLD_INDEX=1`, in the profile `panzer`): `table[i].x` of a table of less than 256 bytes is worked out as a char, with its `exts.b` or `extu.b`, in
  the game as by 5.0, but the values that a loop steps are looked for first, as if the offset were whole. 5.0 finds only the char, and steps nothing. In a loop that counts down the
  char is what is stepped (`add_06092C68`). `draw_06096D30` went from .84 to .99, `add_060998C8` from .60 to .91.
  A small table that is a part of what a variable points to, `t->trail[i]`, keeps its char, and the loop steps that (2 of the same setting): `add #12,r4 / extu.b r4,r3`.
  Not a local array, not a table with a name, and not one that a pointer in memory leads to.
- **Nothing is stepped in a loop that counts up to a limit that isn't a number** (`MDL_OLD_IV` 262144, in the profile `panzer`): `for (i = 0; i < many; i++)` works out `i * 12`
  each time. Loops that count down from an unknown number do step, and so does `do { ... } while (i < 3)` with a `break` in it. The limit has to be looked at the
  first time a loop is seen: once its test compares addresses it isn't a number any more either. Sega's library has cases against it (.8953 to .8934).
- **Bit fields** (`GEN_OLD_BITS=5`): one in 32 bits is written by calling `_bfslu`, never by `or #4,r0`. Sega's libraries do that 239
  times. A constant put into one counts as a use and is kept in a register (`MDL_OLD_IMM=4`): `mov #1,r13 / ... / mov r13,r0`.
  A constant that isn't in a register goes in by its byte, with both `and` and `or` even for a single bit: `mov.b @r3,r0 / and #191,r0 /
  or #64,r0 / mov.b r0,@r3`, and `or #0,r0` for 0 (4). 5.0 leaves out the one that does nothing. Found in Panzer Dragoon's first episode; then
  `SCL_SetColMixMode` and `SCL_DisableBlur` of Sega's library came right too.
- **The slot of `rts`** is filled over `add #4,r15` too (`PEP_OLD_LEAVE=1`). To 5.0 freeing the frame touches all memory.
- **Constants kept in a register** (`MDL_OLD_ENTRY=4`) are loaded at the routine's entry, unless one block outside loops has all the uses, or each use
  is reached from their common block with no other way into it. 5.0 looks for the best place, such as the front of a loop.
- Such a number (not an address) whose first use is in an inlined routine is loaded before the whole of that routine, and where one block has
  all its uses and there was a choice of ways to get there, at the entry (`MDL_OLD_START=7`). From five routines of the game; the library has no case.
  A block in braces, such as a macro's, isn't an inlined routine and doesn't count.
- **Conversions** (`MDL_OLD_CAST=82`): an operation on chars and shorts is done in 32 bits with its `extu` and `exts`; 5.0 makes it
  narrower. So is `x op= y` (2): `t->turn[0] += t->time * 5 + 51` has no `exts.w` of the sum (`go_06095DC2`). 16 of it is the operation below a conversion: without it `at[1] += at[3]` adds in the other
  order. `random_number` and `step_060974E2` are exact by it, and two more routines of the library.
- `x &= ~0x26` with a 16-bit x is `mov #-39`, 5.0 loads H'0000FFD9 (`MDL_OLD_MASK` 1 and 2 of 15).
- `x & 0xffff` is `and` with H'0000FFFF from the pool, also as `x &= 0xffff` (`MDL_OLD_MASK` 4 and 8); 5.0 makes it `extu.w`, and so does the arcade's.
  So an `extu.w` in old code comes from an unsigned short, never from a mask.
- **Copies of what a pointer gave** (`MDL_OLD_COPY=6`): with `a = *p; b = a;` both in registers, 5.0 makes one variable of the two. The compiler of 1994
  keeps them apart if `a` is a variable of the program (2), and they don't share a place on the stack either (4). Other copies are joined as in 5.0;
  keeping all of them apart (1) spoils some 60 exact routines. Nothing exact is lost with 6 in Panzer Dragoon, and nothing changes in Sega's library.
  One routine comes much nearer (`take_hits`, 0.84 to 0.91), and the frame of another is right to the byte; one that isn't solved goes further off
  (`see_band`, 0.79 to 0.61), so there may be more to this.
- **Masks** (`MDL_OLD_IMM=1`, with the 4 above 5): in `(x & 4) == 4` the 4 is used twice and gets a register (`mov #4,r7 / and r7,r3 / cmp/eq r7,r3`). 5.0
  takes the second one for an immediate that costs nothing (`and #4,r0 / cmp/eq #4,r0`). The game has 30 of the first kind and 3 of
  the second, as the atolm project (Panzer Dragoon Saga) counted before us. DMA: 0.733 to 0.881 with this rule alone. Only the same constant counts:
  `(x & 15) == 1` compares with an immediate (four routines of the game, and `GFS_Fread` goes from 0.91 to 0.98).
- **`if (++n > 5) n = 0;`**: that 5 doesn't count as a use when registers are given to constants, and is loaded for the test alone, even where a
  register holds the same number (`MDL_OLD_IMM` 64). With `n > 5`, or a short n, it counts. From two menus of the game, 12 tests.
  Where `n` is reached through a pointer or is a member (`++*p > 5`, `++t->place > 9`), 5.0 has another operator in its tree. There the 5 does
  count when registers are given out, only the comparison doesn't use the register (`MDL_OLD_IMM` 256 and 512, so 965 in all). So `9` in
  `if (--t->place < 0) t->place = 9;` is loaded anew as well. 5 tests in the same two menus.
- **A local array's address** (`MDL_OLD_TEMP=11`): with `long seen[2][3]`, the address that several calls get is worked out once and kept in the
  stack frame (`mov r15,r3 / add #16,r3 / mov r3,r5 / mov.l r3,@r15`, later `mov.l @r15,r5`), however often it's used: 5.0 gives it a saved register
  from three uses on (1; 8 for the registers left over in a block). The address plus a number isn't kept as well if the address itself is first
  worked out inside that sum (2): `mov.l @(12,r15),r5 / add #12,r5` at each use. A copy of that temporary, or it plus a number, isn't given one of a
  block's left-over registers either. A pointer the routine was given isn't meant: it gets its register
  as in 5.0. From seven enemy shots of the game; Sega's libraries come closer too (.8856 to .8863).
- **A copy of a shared address** (`MDL_OLD_SHARED=4`): in `p->place[17]->a = 7; p->place[17]->b = at; ...` the address of `place[17]` is worked out
  once; what the later uses get is a temporary that only copies the first one. With a weight of 3 it has no saved register in the game and stays
  in the stack frame (`mov.l r4,@r15`, later `mov.l @r15,r2`); 5.0 gives it one. With a weight of 4 both do. Only such a plain copy is
  meant, and only of an address worked out as a number: with copies of pointers as well (+16) about ten routines are lost that were right, with all
  temporaries more than fifty. Six routines of the third episode's boss, which differ only in a number, show it.
- **The sign of a value, next to other zeros** (`MDL_OLD_SIGN=3`): if zeros of the same block share a register, `x >= 0`, `x < 0`, `x > 0` and `x <= 0`
  compare with it (`cmp/ge r12,r3`), not with an immediate 0 (`cmp/pz r3`). And the 0 of `> 0` and `<= 0` counts as one of them, so that
  a single `p->y = 0;` before `if (p->left <= 0)` is enough; that of `>= 0` and `< 0` doesn't. `== 0` is always `tst r3,r3`. What showed it: the
  routine that fires the dragon's shot, in two episodes. It is the same but for one more `p->at[1] = 0;`, and has `cmp/ge` in that one, `cmp/pz` in
  the other. It also gives `arcsine` and `arccosine`, which begin by setting a variable to 0 and go on with `if (x < 0)`.
- **Not a rule, but the C**: a pointer in a saved register though no call comes while it's used (`mov.l =drawn,r13`) is a variable that's copied to another
  one, say `Drawn *e = d;` in a macro. The two are merged, and merged ones never get r4 to r7; 5.0 does the same. Giving saved registers to all
  constants of some weight instead looked right in one routine and was wrong in another.
- **`i = 0; i < n`** with both unsigned: the 0 that i starts with is put into the loop's first test (`mov r4,r3 / cmp/hs r6,r3`, 1048576 of
  `MDL_OLD_IMM`), as for signed ones. 5.0 compares i itself. From Sega's own programs.
- **Two equal masks in a row** stay two: `and #15,r0 / and #15,r0` in `set_imask(get_imask())` (`PEP_SKIP` 2, so 14 in all). 5.0 makes one of them.
- **Around `ldc`** the scheduler leaves the instructions as they are, but only up to the last `ldc` or `stc` of the block: what comes after it changes places as
  anywhere else (`ASM_OLD_STC=1`). From Sega's own programs.
- **`x & 128`** with a 32-bit x is `tst #128,r0`, and the 128 isn't kept in a register (`MDL_OLD_IMM` 128); 5.0 does so only up to 127.
- **Slots** (`PEP_OLD_SLOT`, 1 and 4): nothing from behind the `if` is put into the slot of its `bt.s` or `bf.s`, and no store through `gbr` into the slot of a jump.
- `x &= c` and `x |= c` on a field out of reach load the constant first and then the r0 of `@(r0,rN)` (`PEP_OLD_CONST=3`): 27 of 28 in
  Sega's libraries.
- **Whole passes are missing**: nothing computed in one block is used in another (`MDL_OLD_GCSE=15`), and a loop that runs once stays a loop
  (`MDL_NO=64`), unless it was written out, see above.
- **A big routine isn't optimised at all**: the compiler gives up at a number of uses of common expressions. 5.0's limit is 512, the old one is
  250 (`MDL_USES=250`; `MDL_LEAVES` is the one for different expressions, 2048 in both as far as we know). Three big routines of
  the game show it: one of 1,051 instructions and one of 680 still are optimised, one of 1,106 (`fly_0609BE68`, all its bytes right) isn't any more. So
  a long routine that reloads everything for each statement needs no other explanation: DragonRay went from 0.26 to 0.73 with this alone.
  How the number was found: `fly_0609BE68` has 252 uses, one more than a limit of 250 lets through, so the limit is no higher; a routine of 1,448
  instructions (`draw_06094504`) is optimised, and has 238 in our C. The place where the compiler gives up also shows in the routine after it, as it leaves
  something behind: with 240 to 256 `DragonRay2` is 0.96, with 225 or 257 it is 0.83.
- **Loops**: `table[i]` is computed afresh each time, `i << 2` is stepped, `i * 4` isn't (`MDL_OLD_IV=167`); the game steps `i * 12` too (231, 64 more), the library has a case against that.
  In the game `i * 4` is stepped after all, but not in the loop's first block (512), and never for a table whose address is read from memory,
  `&t->parent->marks[i]` (1024). At most three values are stepped, those used last. So where the game steps the `i * 4` of one call only, that call
  was in a block of its own, as a macro makes it. `for(;;)` and `while(1)` have no jump to a
  test (`MDL_OLD_ENDLESS=1`).
- **Loops that count down** (`MDL_OLD_IV` 32, `MDL_IV_TEMP=101`, `MDL_OLD_DOWN=1`): where two arrays share the index `i << 1`, that is stepped too. With
  `i >= 0` against a constant, and two rounds written out, the test stays at the end and a `bra` leads to it. From 15 routines of the game, all with a number of rounds that is known. Where it isn't,
  as in `for (i = p->n - 1; i >= 0; i--)`, the test is made once in front (`step_060974E2`).
- **A `for` of which two rounds are written out** (`MDL_OLD_DOWN=255` for the game, 1 for the library): it always keeps the jump to its test, also with a
  number that is known, and also where the test became one of a pointer against the table's end. Where the game has no such jump, the source had
  `do … while`; the clearest case is `set_colours_06013FD8`, which is the same again when it is written so. A loop that was turned to count down to 0
  has none. The same holds for a counted `for` that is *not* written out, be it that its rounds are odd and can't be divided by three (8: seven rounds in
  `shoot_060A24C0`) or that it has ten statements or more (16: `break_060A1BA4`). Not for a test with `>=`, as in `for (i = 4; i >= 0; i--)`, nor where
  the test became one of a pointer.
  Nor is a loop written out whose body has branches, and it keeps the jump too (32: `move_06097C34`), unless it holds another loop (`send_06097252`) or
  its counter is a `short` (`step_0609C254`). The same with a `switch` in the body (64), where 5.0 doesn't count the rounds at all and then makes the test
  twice, in front and at the end. `draw_0609A838` has no jump and no such test: its loop is a `do … while`.
  With a `switch` *and* a `break` out of the loop it is made twice here too (128), and the one in front stays although both sides are known:
  `for (i = 1; i < 4; i++)` begins with `tst r13,r13 / bt`, the 1 being in a register (`hit_060A367C`, .65 to .98). Only for the test that turning a loop makes:
  an `if (1)` of the source goes away as in 5.0.
- **A short or char counter that counts down is stepped as an int** (`MDL_OLD_IV` 524288, in the profile `panzer`): otherwise a counter that is widened for the
  address isn't stepped (bit 1 of the same setting); with `for (i = 13; i > -1; i--)` the address is stepped after all. Evidence: one routine of 901 instructions, `step_060ADDCA`, with
  four such loops (likeness .61 to .68). Dropping bit 1 altogether spoils three routines whose loops count up. Of the 2,088 routines written in C no other changes its result, save two
  that are only half solved, which lose a little.
- **The start of a stepped address keeps its 0** (`MDL_OLD_IV` 131072, in the profile `panzer`): in a `for` whose body has branches, `table[i].size` is
  stepped from `table + 0`, and where a 0 is in a register anyway it's added: `mov.l =table,r8 / add r13,r8`. 5.0 leaves the 0 out. Ten loops of the game
  have it, in the routines of the first, fifth and tenth episodes that move the spheres of a large enemy. Where the loop starts at 1, the offset goes into the address as in
  5.0 (`wave_06093EC8`, `show_06098990`). Open: `show_0609F874` has such a loop without the 0; there the test became one of a pointer. 65536 does the same in every loop, for trying.
- **Which loops are turned round** (`MDL_OLD_TURN=130`, 400 for the game): the test goes to the end, and once more to the front, only in a loop of at
  most that size. The number is hardly fixed by anything: a loop of the first boss needs more than 130, the library is the same with any.
  A loop that compares two variables, a pointer with its end, isn't turned round above about 130 (`MDL_OLD_TURNS=65666`): loops of 149 and 163 show it,
  while those counted against a number are still turned at 160 to 202.
- **A variable's address in a loop** (`MDL_OLD_ADDR=1`): in `p = &v` it is taken once, in front of the loop. Only the game's code has this, the
  library has the opposite, so it is in the profile `panzer`.
- **`x > -1`** becomes `x >= 0`, and that 0 is a constant like any other (`MDL_OLD_GT=1`): where a register holds 0 it is `cmp/ge r12,r3`. A written
  `x >= 0` is always `cmp/pz`. So the two can be told apart in the code. From the game's weapons, in every program that has them.
  Not in a loop's own test (`MDL_OLD_GT` 2): `for (i = n - 1; i > -1; i--)` stays `>` there, and ends with `cmp/gt`. Such a loop counts as one with
  `i >= 0` otherwise, so there is no jump to its test (`MDL_OLD_DOWN` 256).
- **A fault of the old compiler: a loop's end isn't checked against the type of its index** (`MDL_OLD_TEST=1`). When a stepped address takes the counter's place in the test,
  `i > -1` over a table of 12 bytes each becomes `p > table + -12`. The offset has the type of the index, and for a table of up to 255 bytes that is an unsigned char: -12 turns into +244.
  The loop then compares with an address beyond where it starts, and **never runs**. 5.0 sees that the number doesn't fit and keeps the counter. Two routines of Panzer Dragoon's fifth episode,
  `step_060AD5C0` and `step_060ADDCA`, draw four rows of scenery each with the same lines of C; the third row has the table of 168 bytes, its end is `table + 0xf4`, and it was never on the
  screen. In source for the old compiler, write `i >= 0`.
- **After a `? :` or an `if`**, what the condition left in the scratch registers isn't used again by the second value (`GEN_OLD_SPLIT=3`: 1 for
  `? :`, 2 for `if`): `bf L / ... / L: mov.l =limit,r2` loads the number again. The `if` is from Sega's own programs of December 1994, where the source is
  certain; the library has no case against it.
- **`switch`** (`GEN_OLD_SWITCH=1`): the comparisons stand behind the cases, with a jump to them in front.
- **`switch` over a known number** (`MDL_OLD_SWITCH=1`, `GEN_OLD_SWITCH` 32), as in an inlined routine that is called with a constant: only the case
  that is reached is written, without a comparison. The numbers in the other cases are still counted when registers are given out, and may keep one
  that nothing reads: `mov #8,r8` at the top and no use of r8. That is how such a `switch` can be told.
- **Equal numbers in a block** are one value, and the first of them stands for all: if that one is an immediate, the others get no register either.
  The game has an exception: the 0 of `p->at[0]`, which is added to the address and never seen in the code. The next 0 takes its place
  (`MDL_OLD_REP=1`). For all numbers alike (2) it is wrong.
- **A routine that never returns** saves the registers it uses all the same (`GEN_OLD_FOREVER=1`). 5.0 sees that nobody will want them back. From
  the second processor's loop in the game; the library's one case, `DBG_IntrProc`, comes closer too.
- **`set_imask(0)`** has its `or #0,r0` (`GEN_OLD_OR0=1`), 5.0 drops an `or` with 0. Both places in the game's main program have it.
- `x * 10` is `(x << 1) + (x << 3)`, 5.0 has `(x + (x << 2)) << 1` (`GEN_OLD_MUL=1`).
- **`v = x++` on a variable whose address has no register** (`GEN_OLD_POST=1`) is done as `v = (x = x + 1) - 1`: the address goes into the register the value is
  for, and is loaded again for the store, `mov.l =x,r4 / mov.w @r4,r4 / add #1,r4 / mov.l =x,r3 / mov.w r4,@r3 / add #-1,r4`. 5.0 loads it once. All 88 places in the
  game where the address got no register are so, in routines that use the variable several times over; where it got one, and in a plain `x++;`, it's loaded once.
  13 routines came nearer, none went away (`step_060AC340` .95 to .99). The library has no such place.
- **`x |= n` on a global whose address has no register** (`GEN_OLD_POST` 2; `&=` and `^=` too) goes the same way: `mov.l =x,r0 / mov.w @r0,r0 / or #1,r0 / mov.l =x,r3 / mov.w r0,@r3`, the address
  loaded twice. Not for a variable on the stack: there the library has the plain form (`SPR_3SetDrawSpeed`). Only two places of the game show it, both in `step_0609530C`; nothing else changes with it.
- **Variables in memory** are read again more often: at the last use, into another register (`GEN_OLD_RELOAD=1`), and as the value of an
  assignment to them (`GEN_OLD_VALUE=59`; but in `a = b = 1` with globals the register is used again). In `x->a = x->b = 1` with shorts
  or chars the constant is copied to a second register, not read back (`PEP_OLD_COPY` 8), but a short that is wanted in r0, such as a divisor in `t->wait = 40; x = y / t->wait;`, is
  read back: `mov.w @(r0,r14),r0` (16). A shared value that is stored is computed in a scratch register and copied (`GEN_OLD_CHAIN=1`).
  That second register may be the one an address was in (`GEN_OLD_VALUE` 16): `mov.w r1,@(r0,r3) / mov r1,r3 / mov.w r3,@(r0,r2)`.
  So it is as well where an address that a register holds is shared, kept on the stack, and used with a distance for an argument (32): in
  `f(p->v[0], p->v[1])` the address `p->v` is `p` itself: `mov.l r13,@r15 / mov r13,r5 / mov r13,r4 / mov.l @(4,r5),r5 / mov.l @r4,r4`. The two
  copies are what is left of two loads from the stack. 5.0 copies it to a scratch register, stores that and goes on with it. Found in a routine
  that seven programs of the game share. Where there is no distance, or no argument, the register itself is used, as in 5.0.
- **A shared value as an argument** (`GEN_OLD_CHAIN` 8): in `f(p[0], p[0])` the value goes into a scratch register, is stored, and is copied to r5 and
  r4 (`mov.l @r12,r2 / mov.l r2,@(8,r15) / mov r2,r5 / jsr / mov r2,r4`); 5.0 loads it into r5 at once. Neither main nor the library has another case.
- **`*x->p |= n`** (also `&=`, `^=`) takes r3 for the pointer whatever was used last (`GEN_OLD_PICK` 2048): 34 of 34 in the game. `x->m |= n` doesn't do
  this in the library.
- **`p->x &= c` and `p->x |= c`** as a statement, with p a global pointer: p goes to r3, as if no register had been chosen before it
  (`GEN_OLD_PICK` 8192). 4 of 4 in the game. With p in a register nothing changes; nor does it in `p->x &= c, y = 1`.
- **`table[i]` with the index in r0**, `mov.l =table,r3 / mov.l @(r0,r3),r0`: the table's address goes to the next register down from the last one
  chosen (`GEN_OLD_PICK` 16384); 5.0 always takes r1. 11 of 11 in the game, never r1. A plain number keeps r1: `mov #90,r1 / mov.b @(r0,r1),r0`.
- **`table[i] |= n`** (also `&=`, `^=`) with a variable index: the element's address goes to r3 whatever was used last (`GEN_OLD_PICK` 65536), as if no
  register had been chosen before it. 10 of 10 in the game; the library has no case.
- **`x->m &= n`** (also `|=`, `^=`) with a short m that is out of reach of `@(n,rN)` and n from 0 to 255: the address goes to r3 whatever was used last
  (`GEN_OLD_PICK` 131072). From Sega's own programs. With a mask such as `~4`, which can't be done in r0, the registers take turns as usual: 9 routines of the
  game say so.
- **A 32-bit product by a constant** is `mul.l`, also of a short (`GEN_MUL_L=13`). `muls.w` with a constant is always a 16-bit one, such as the index of an
  array of structs or any product cast to a short: an `exts.w` follows it.
- **`(x >> 20) + 16`**: a number added to a long shifted right by 16 to 23 goes to another scratch register, `exts.w r3,r2 / add #16,r2`
  (`GEN_OLD_LEFT` 512). 72 of 72 in the game.
- **`t->list[i][2] = t->at[2]`**, where `i * 12` is held in r5 and not used again after this: the address goes to the register the list was loaded into,
  `mov.l @(r0,r4),r3 / add r5,r3`, and r5 is left alone (`GEN_OLD_LEFT` 1024). 5.0 adds the other way, `add r3,r5`. Only where the value has yet to be
  loaded: with the value in a register, and for an address that is read, the game does as 5.0. Seen in 3 routines of the game; the library has no case.
- An unsigned value from memory is extended before it is tested (`GEN_OLD_TEST=1`), and what r0 holds is forgotten at a conditional branch
  (`PEP_R0_FORGET=3`).
- `x |= 32` on a field out of reach doesn't use r0 as the index when `or` needs it (`GEN_OLD_MEMBER=1`).
- **Where the constants are written** (`PEP_OLD_POOL=14339`): the compiler adds up what the code since the last constants may come to, and at a
  jump that passes 462 bytes it writes them behind the jump before. That rule and that limit are 5.0's. The old one has the limit for
  longs too, and counts an address each time it is used. A plain number is counted once between two jumps (2048), as 5.0 does with
  addresses as well: `mov.w =0301,r1` in five statements is 5 * 4 + 2 bytes. Where there is no jump for so long that the constants must be written in the
  middle of a statement, behind a jump of their own, that happens at 464 and not at 462 if there is a 16-bit one among them (4096). Its sizes, in bytes:

  | what | size |
  |---|---|
  | a routine's start | 60 |
  | `movt / add #-1 / neg`, a one-bit field compared with 1 | 2 in all (8192), but only where the comparison begins a block; behind a call in the same block it counts in full, 6 (`PEP_OLD_COUNT` 2): `step_06094A40` is exact by it |
  | its end | 52 |
  | a return before the end | 24 |
  | a constant | 4, and its own size again if it is written: 4, 6 or 8 |
  | an access to a local | 8; in the game a long read from the stack is 10, or 2 while something is pushed, and taking back what was pushed is 4 (`PEP_OLD_POOL=16135`: 4, 256, 512 and 1024 on top of 14339, in the profile `panzer`; the library is a little better with 8 everywhere) |
  | a scratch register (r0 to r3) put into a local while something is pushed | 10 (`PEP_OLD_COUNT` 1, and with the rule above 3; another register 8): the routine that starts an episode, in twelve programs of the game; the library has no case |
  | the address of a local | 2, 4 or 6: 2 more than 5.0's |
  | a call; a jump; a conditional jump | 10; 10; 14, as in 5.0 |
  | anything else | 2, as in 5.0 |

  They weren't read anywhere but solved for: each jump of the library tells whether the sum before it is over 462 or not, about 950 times.
  With this table, and before 2048 and 4096 were known, 406 of 489 routines had all their constants in the right places, and to make any one of the sizes 1 or 2 more or less
  gives fewer, in the library and in Panzer Dragoon. About 25 sums were still wrong, most by 2 to 8 bytes: the numbers
  that were counted twice. One wrong decision moves all that follow in the file, and with them the addresses that the scheduler goes by: **a source file
  must have all its routines, in their order, for the later ones to match.** `PEP_POOL_BEGUN=n` starts the sum at n, for a file whose
  first routines aren't there yet.
  `PEP_POOL_EACH=n` starts every routine at n: a way to see whether one is right but for its neighbours.

- Open: in the first episode's boss routines `step_06091884`, `step_06091EF8` and `step_06094BF0` the first constants come right only if the routine's start is
  48 and not 60, exactly 48. `step_060976D4` of the same file needs 60, `step_06095854` and `step_06095290` have the same bytes only with 60, and the main program
  loses the bytes of 127 routines with 48. `step_06091884` and `step_06095854` save the same registers and have the same frame, so it may be something
  between the start and the first constants. It isn't the loads of kept addresses, nor the calls of `_bfslu`,
  nor 8 for a stack read with 12 for `bt`: each makes the three exact and spoils others.
  Two more of the kind, from the second episode: `place_on_curve` and `go_on_curve` come right only with 36, exactly 24 less. Both put two of their
  parameters on the stack at the start, but to count those stores 12 less each spoils the bytes of 51 routines of the library.
  Still open: where the constants have to go in the middle of a statement, the count from a routine's start is a little too high. In five routines of the
  first game tried the old compiler writes them one to four instructions later, as if 2 to 8, 8 to 14 or 18 to 24 less had been counted, and no one size explains all
  three. Behind a jump inside a routine the same count is right.
- **Some files of a game may place them otherwise** (`PEP_OLD_POOL=1823`: 8 and 16 on top of 1799, which is 16135 without 2048, 4096 and 8192). 462 is then the limit only from a routine's start and where the
  code holds a 16-bit constant; else it is 5.0's 972. A 16-bit constant behind the last jump doesn't count if that jump was already past 462.
  In Panzer Dragoon it is so in `gauge.c`; `draw.c`, `collide.c` and `options.c` have 462 everywhere, and so has the library.
  Why isn't known. A source file can say it itself, in a line `compiler: PEP_OLD_POOL=1823`, which `match.py` reads.
- **An access to memory where the address isn't a multiple of 4** (32 and 64 of `ASM_OLD_RESULT`, on top of 3). It has to wait there, but not if everything
  else that is ready uses the register the last instruction put its result in: `mov #0,r7 / mov.l r2,@-r15 / mov r7,r6`. Not for a constant's load, nor if the
  access uses that register too, nor if it is only free now that the last instruction has read a register, nor behind a load or a branch.
  The same where the others wait for the last *two* instructions between them (128, so `ASM_OLD_RESULT=227`): `mov r13,r3 / mov r15,r5 / mov.w r12,@(r0,r13)
  / add #76,r3 / add #4,r5`. What the access itself waits for, or whose reading it has to wait for, must then lie further back than those two. A call starts
  this afresh. Found in the fourth episode's `aim_` routines; ten routines of the game and `STM_GetInfo` of Sega's library came right with it, and none was lost.

- A jump to where the equal ends of two blocks were joined: if r0 has held the constant that end begins with for longer, the second load of
  it goes, and the jump's slot stays empty (8 of `PEP_OLD_SLOT=61`). Where the last of the block is `add #n,r0`, it goes into the slot of its `bra`.
  That is so for a constant from the pool. For a short one (`mov #32,r0`) the instruction before the jump goes into the slot after all (16).
- Two passes of the peephole stage didn't exist yet: the one that puts a copy into the operation after it, and the one that loads what
  is compared into r0 (`PEP_SKIP` 12; the second makes little difference, so it is less sure).
- `ASM_SPECREG=1` isn't a difference of the old compiler but the way around a bug in 5.0 Release 26, Hitachi's own program included: it
  can read the result of a multiplication (`sts macl,r0`) before the `mul.l`. The game never does.
- Of the arcade's rules: `MDL_LOOP_INV=27`, `GEN_MEM_INDEX=1`, `MDL_ARG_CONST=3`, `PEP_AUTOINC=3`, `GEN_R0VAR=1`, `MDL_TEST_REPLACE=1`, `MDL_MASK_AND=1`.
  Together they give 0.010; the last four little each, so they are less sure.

From Panzer Dragoon itself, tried on the library after that:
- It was called with `-speed` and a limit for inlining of 12 to 16 (`-inline=12` here; 5.0's own is 20).
- It isn't quite the compiler of Sega's library: `*p++ = x` steps p before it stores, and `while (n--)` tests a copy (32 times in the game, the
  other form never; the library is the other way round). the profile `panzer` has this difference (`PEP_OLD_EXT=31812`, together with the last point under Extensions).
- Two shifts don't wait for each other, though both set the T bit (`ASM_OLD_SHIFTS=1`).
- Where the scheduler's 32 entries are full in the middle of a block (`ASM_OLD_WINDOW=32`, `ASM_OLD_FULL=27`), the last instruction that sets T, and all behind it,
  stay as they are; the rest is scheduled, counting the address 2 too high if nothing in the 32 could be moved.
  A block that ends by itself exactly with the 32nd entry, with its `jsr` say, is not such a case: no 2 too many after it (16 of it).
- A scratch register that holds what was just saved on the stack is not as good as an empty one (`GEN_OLD_RANK=217`). The library agrees.
- What is read by `*p++` and stored at once goes through r1, also where `exts` or `extu` makes the next value in the old register; a load from the stack doesn't keep its register in use (`PEP_OLD_COPY=27`).
- Signed `/ 2` is done in place, `/ 4` and up call `_divls` (`GEN_OLD_DIV=1`). A constant divided by a short, put into a short,
  is a division of 16 bits: `t->turn = 2161 / t->wait;` calls `_divws` with both in registers, unextended (8; one routine of the third episode, and the fifth has eight calls that look alike); `t->a = t->b / 3;` calls `_divls`.
  Two exceptions (256 and 512, so 995). A constant from the pool (`mov.l =x,r3`) doesn't wait as the others do: the game has `mov.l =transform,r3 / mov.l @r6,r6 / add #28,r5`.
  And what may come only now that the last instruction has read the register it writes counts as following it at once, unless it is an access to memory.
  The first puts the first difference in twelve programs' sweep right, the second gives `init_06090558` of the second episode its bytes; in 2,018 routines of the game
  one that isn't right anyway gets worse, and the library stays as it is.

- **`x->a += x->b` where both are too far off for a displacement** (`GEN_OLD_FAR=1`): b is loaded first, `mov.w =00D2,r0 / mov.w @(r0,r14),r2 / add #-12,r0 /
  mov.w @(r0,r14),r3 / add r2,r3 / mov.w r3,@(r0,r14)`. 5.0 has the address of a in r0 when it comes to b, and works out that of b in another register.
  The offset of a structure in a structure counts in full: `t->left -= b->hit.d` with `hit` at 76 and `d` at 13 in it is too far off for a char, though neither number is.
- **A branch to a test that was just made goes to that test** (`PEP_NO_THREAD=32`): in `if (a <= 0 && b) x(); if (a <= 0) y();` the first test's branch
  goes to the second `cmp/pl`, which is made again. 5.0 sends it past the second one. A branch to a block that holds nothing but a jump is still sent on.
  Found in one routine of the third episode.
- **Not a rule, but the C**: a structure of a single short is copied through its address, `mov r2,r3 / add #2,r3 / mov.w @r2,r1 / mov.w r1,@r3`, a plain short
  through r0: `mov.w @r2,r0 / mov.w r0,@(2,r3)`. So where the former stands in the game there is a `struct { short turn; }`, or an array of them.
- A jump table's dispatch stands behind the cases (`GEN_OLD_SWITCH=3`).
- The jump from a `switch` to the dispatch of its jump table goes through r3, and r3 then counts as the register chosen last, so the first case
  starts with r2 (16 of `GEN_OLD_SWITCH=23`).
- `x & n` with x just computed and n from 0 to 255 is done in r0 (`and #n,r0`) also where the result is wanted in another register, if it is then
  extended: `and #1,r0 / exts.w r0,r13`, where 5.0 has `mov #1,r13 / and r0,r13 / exts.w r13,r13` (`GEN_OLD_AND=1`).
- The jump from a `switch` to its comparisons keeps r3 free for itself, not r1 (4 of `GEN_OLD_SWITCH=23`). It shows when a variable dies there: one that
  was given a saved register moves to the lowest scratch register that is free for its whole life, so `while ((what = *p++) != 0) switch (what)` is
  `mov.l @r4+,r1 / tst r1,r1 / ... / mov r1,r0`. With the jump keeping r1, it was r2. One routine of the library is nearer to it, none further.
- A table's address is never put into r0 to read `@(r0,index)`: it is added to the index. No case in the whole game (`GEN_OLD_INDEX=251`).
  Nor where the index is kept on the stack: `mov.l @r15,r4 / mov.l =table,r3 / add r3,r4 / mov.w @r4,r4` (128). Three drawing routines of the fourth
  episode's boss, 1636 instructions in all, became the same byte for byte by it, and `DMA_ScuStart` of Sega's library.
- `f->at[2] = hit[2]`, with `hit` kept on the stack and the target too far off for `@(n,rN)`: the read's `add #8,r2` stays an instruction of its own
  (32 of `GEN_OLD_INDEX`). A later stage joins it to `mov.l @(8,r2),r1`, also where r2 is loaded from the stack next (`PEP_OLD_FOLD=1`; 5.0 takes
  that load for a use of r2), but not at the end of a block, and there the game has the two apart.
- So for what is out of reach of `@(disp,rN)`: the address of an array's element is added up (`mov r4,r3 / add #32,r3 / mov.w @r3,r2`), a plain member is read
  by `@(r0,rN)` (8 and 16 of the same setting). The code tells the two apart, which helps to find the structures.
- Blocks are joined again once jumps to jumps are shortened, so the slot of the next jump is filled (`PEP_OLD_MERGE=1`).
- After that, the result of a call or a sum goes straight to where its copy would go, once more in every block (8 of the same setting): where the cases of a
  `switch` share an ending, all but the last of them have `exts.w r7,r0`, not `exts.w r7,r3 / mov r3,r0`. Five routines of the game came right by it and none was lost;
  the library stays as it is.
- A value on its way from memory to memory doesn't go through the register its address was in (`GEN_OLD_RANK` 256). In the game about 160 against 7;
  a value that is used for something else does go there.
- `*p++` is loaded through a copy of p that is taken away later, so it still counts when the next register is picked, unless the value is only tested
  (`GEN_OLD_PICK` 8, 512 and 1024): `mov.b @r7+,r3 / tst r3,r3`.
  If it is multiplied, the copy counts even when no register is free for it (4096), so `points[*p++]` starts in r2:
  `mov.w @r14+,r2 / mov r2,r3 / shll2 r2 / shll2 r3`.
- What is read from memory and then multiplied by a constant that isn't a power of two doesn't go into the register its address was in either
  (`GEN_OLD_RANK` 1024): `mov.l @(16,r14),r2 / mov.l @(24,r2),r3 / mov r3,r2 / shll r3 / add r2,r3`, 9 of 9 in the game. With a power of two
  (`shll2 r2`) it does. So it does if the address was worked out first, as in `sine[t->turn & 4095] * 1536`: `add r1,r3 / mov.l @r3,r3 / mov r3,r2` (2 of 2).
- An index that is a member out of reach of the short form, in an address that is made in r0, `t->list[t->which]->kind`, goes through two registers
  (`GEN_OLD_RANK` 2048): its address is made in r3 and it is read into r2: `mov.w =142,r3 / add r14,r3 / mov.b @r3,r2 / shll2 r2 / add #104,r0 /
  mov.l @(r0,r2),r0`, 28 of 28 in the game. SHC 5.0 has it all in r3. The library has no such place, and nothing else in the game changes.
- `x->n++;` or `x->n -= 6;` as a statement, with a `char` or `short` that is reached by `@(r0,rN)`: r0 counts as the register chosen last, so the
  value goes to r3, whatever came before (`GEN_OLD_LAST` 256). It showed most at a `case` that the one before runs into, and looked like a rule
  about labels first; as that it spoiled ten routines that were right.
- **A number to be stored isn't taken from r0** when r0 only happens to hold it, as the offset in `@(r0,rN)` (`GEN_OLD_HELD=1`): `t->left = 100` right after something was stored at
  offset 100. The game has `mov r0,r3 / mov.l r0,@(36,r14)`, the number on its way to r3 as anywhere else, and what follows isn't shared with the other cases of the `switch`. 5.0 stores r0
  and is done. For int and long only. Seen once, in an explosion of 937 instructions that is the same but for this (`step_060A5CA8`, .96 to the same code); the library and Sega's programs don't
  care.
- The same holds inside a condition, `if (--x->n <= 0)` (`GEN_OLD_LAST` 512), and the register kept for the jump counts then: value in r3, the next one
  in r2. Not when the comparison needs a register for a constant, `if (++x->n >= 16)`: there it goes on in turn (59 against 1).
  Hitachi's library is slightly nearer with these three, with as many exact routines as before.
- `add #-1,r2 / mov.b r1,@r2` isn't joined into `mov.b r1,@-r2`: 13 of 13 in the game (`PEP_AUTOINC` 2).

**Routines that keep their variables on the stack** (more than 250 uses, so nothing gets a register) had rules of their own to show. All were found in the fifth episode of the game,
whose largest routines, about 2,000 instructions each, are so; the library and Sega's programs stay as they are with every one of them.
- A pointer from the stack goes into r0 when a field's offset and an index are added to it (`PEP_OLD_COPY` 32): `t->parts[i]` is `mov.l @(48,r15),r0 / ... / mov r0,r2 / add #108,r2 / add r2,r3`.
  5.0 loads it into r2 and adds 108 there. Eleven places to none.
- The value of an assignment isn't read back from the stack when it's used as an address (`GEN_OLD_VALUE` 64): `(b = part)->c = 6` stores b and goes on with the register. 104 to 3.
- After `p->c = 1`, a small number for which r0 is needed, with p on the stack (`GEN_OLD_LAST` 1024): the next choice starts with r3 again, and a long number stored by the very next statement goes on from p's register.
- After such a store, addresses that scratch registers hold are forgotten (2048), so `sounds[last].what = -1;` loads the table again, which then becomes a copy: `mov r1,r2 / add r2,r3 / mov #-1,r1 / mov.w r1,@r3`. 59 to none.
- If p was still in a register from the statement before, the load goes into that same register (4096): `mov.w r3,@r2 / mov.l @(12,r15),r2 / mov #0,r0 / mov.b r0,@(2,r2)`.
- A `short` or `char` on the stack is stored through r0; the register its value came from, if it's r3, counts as the one chosen last (8192).
- `t->life -= n` with `life` too far off for a displacement and `n` a `short` or `char` on the stack (`GEN_OLD_FAR` 2): n is loaded first, through r0, `mov.w @(22,r15),r0 / mov r0,r2 / mov.w =0154,r0 / mov.w @(r0,r3),r1`.
  5.0 has r0 taken already and makes n's address in a register. 34 to none. If `t` is on the stack as well it's still loaded before n (4).
- The far jump from a `switch` to its jump table goes by r3 (8 of `GEN_OLD_SWITCH`), as the one to its comparisons does. All five in the game.
- Constants are written by other sizes (`PEP_OLD_COUNT` 4 and 8, so 15 in all). A long read from the stack counts 6 if it goes into r3, and 8 into any other register, where the table
  below has 10; an address is counted once between two jumps, not each time it's used; and that of a jump *back* isn't counted at all. Solved for from 246 decisions in the six routines:
  the usual sizes get 66 of them wrong, these 8. 36 blocks of constants stood in a wrong place, now 5, four of them where the C is still wrong. `shcpep` takes a routine for one of these
  if it has locals, saves nothing but r8 and has more than 100 statements; those that are merely short, and so need no register, have up to 15.

These were found in the game. None makes Sega's library worse; the rules for tables and for joined blocks take it from 329 to 333 routines,
and the later ones to 359.

## Not solved yet
Still to do, each seen in one or more routines:
- 100 routines have the same code and other bytes: a constant elsewhere, or a `bsr` over a routine that isn't right yet (18 in `SND_MAIN` alone)
- the order of the sides of `+` (`GFS_GetFad`, `STL_FlowIn`, `SPR_2DistSpr`)
- the branch to a `default` (`SCL_SetPriority`, `SCL_SetShadowBit`, `SCL_SetColOffset`), and what fills the slot of a `bra` (`GFS_Seek`)
- `cmp/eq #-1` comes earlier, with `bf.s` behind it (`GFS_NwFread`, `GFCF_FlowInBuf`, `gfdma_exec`)
- a constant in a register that also serves a comparison with 0 (`SCL_AllocColRam`)
- the order in `SND_ChgPcm` and `SND_CtrlDirMidi`
- the order of a few instructions where two could come first, and which of two free registers is taken. This is most of what is left in Panzer Dragoon

Tried and dropped: two candidates for a register that weigh the same, taken by which is used first, and not by the order of their table. Some fifty near misses of
Panzer Dragoon came nearer, seven of them all the way, but of 181 finished routines 30 to 81 were lost, in each of the five orders tried. Four of the seven came right by
the source instead (the cast below).

## How to write C for it
- `k++; k &= 15;` in two statements; `(k + 1) & 15` gives other code.
- `if (x) { } else { ... }`, or a jump to the end: hardly ever `return` in the middle of a void routine.
- A pointer to a global structure in a local (`Queue *q = &queue;`), and locals for what is read more than once.
- Constants are set before other statements (`n = 128;` first); an assignment stands inside the condition (`if ((v = p->m) != 0) {`).
- Small wrappers are inlined, and stand as routines of their own as well.
- Coordinates are arrays of longs, not structures; two chars that belong together are a structure.
- `NULL` is `((void *)0)`: as an argument it doesn't share a register with a plain 0.
- `x == 0` and `!x` give other code, and so do `while (n--)` and `for (; n--;)`.
- `do { f(); } while (0);` as the last statement keeps the call from becoming a jump.

- A structure within a structure is taken by its address: `Line *line = &thick->line;` is a second variable with a register of its own, and
  `Line *line = (Line *)thick;` is the same register under another name.
- `see(*at)` and `see(at[0])` give other code for `long at[4][3]`: the first is the array itself, the second an address that is computed.
- A value stored on the stack and never read is a `volatile` local, or one whose address is taken.
- Tables at a fixed address may be symbols given to the linker. Then two of them are two constants; written as numbers they're so near each other
  that the second is made from the first (`add #-12`).
- `if (x) { a; } else continue;` leaves a `bra` to the next instruction behind `a`.

- The place of a constant pool depends on every routine before it in the file. Before looking for a rule, see whether the file is the right one: a
  pool too early or too late, or a pair of instructions swapped near one, may only mean that a routine is missing in front, stands in the wrong
  order or belongs to another file. `bsr` or `jsr` to a near routine says which. In Panzer Dragoon, 28 routines came right to the byte that way.
- Try a sum written out before an inlined helper: `a[0] * a[0] + a[1] * a[1]`. The argument of an inlined routine gets a place of its own,
  which changes the registers around it.
- Try `register` on a pointer or a value when the instructions are right and the registers are not. This compiler does listen to it: one
  routine went from 51 to 86 of 100. It isn't a cure for all: of 170 others three gained and most got worse.
- Try a limit with a store in each branch and the value kept: `(a = x[0]) > most ? (x[0] = most) : (x[0] = a);`. Two routines gained 14 and 19 of 100.
- Try both ways to declare what is handed on by its address: `extern T table[]; f(table);` and `extern T object; f(&object);`. The address is the same,
  the choice of what is kept in a register is not. One routine came right that way and three came nearer, of 177 tried.

- Two that weigh the same: which of them gets the register is decided by 5.0's sort, which doesn't keep the order of equals. That is the old compiler's sort too: with one that
  keeps their order, or turns it round, the library falls from 371 routines with the same code to 306 and 325. So look for the cause in the weights, or in the order that they come in.
- Try a cast on an address that is used more than once: `((long (*)(long, long))fixed_mul)(a, b)`, or `(long *)table + 3` for `table[1]`. The code is the same, but
  the address counts for one use more when registers are given out, so two that weigh the same change places. Six routines came right that way. It isn't
  a rule of the old compiler: counted so everywhere, 52 of 111 finished routines are lost.
- Try `i = i + 1;` for `i++;` in a loop over an array named directly. The index stays an index; with `i++` the loop walks a pointer. And `x = x - 1;` before a
  comparison stores first, where `--x` puts the store into the slot of the branch.
- Try `if (c != 0)` for `if (c)` with a `char`: the register it is loaded to changes.
- Try a counter as an array of one, `short wait[1]`, where a value is counted down and set again. The number to store then goes to a register before the
  address and the test uses another one. Four routines came right that way.
- Give a table its size when it is known. `extern Shape t[7]` with a `char` index lets the compiler see how large the product gets, and it adds or
  leaves out an `exts.b`. `extern Shape t[]` can't tell it.
- Try an inlined routine with a pointer that may be 0, `static void put(T *t, int a, long *from) { ... if (from) ... else ... }`, where 0 is handed
  over: the test goes, the registers stay as if it were there. A macro with the same lines gives others.
- Try a comma between two stores to fixed addresses: `*(short *)A = c, p->x = ...;`. The second address is then loaded before the first store.
- Count the rounds of a loop that is written out. Two rounds: the body has nine statements or fewer. Four: more. Stores joined by commas are one
  statement, so this can show that a macro was a list with commas. Without a loop the order of its first constants shows it.
- Try the last `case` without its `break`, above all when an `if` in it ends with one: `if (x) { ...; break; }` and then the closing brace.
- Try a limit that is used twice as a local value, `long near = 128;`, and turn the order of two such declarations round.
- Try `if (a) x = a; else x = b;` where `x = a ? a : b;` is nearly right.
- Try `((long *)t)[0] = 0;` for a first member that is cleared when the address should be ready before the value.
- Try `if (1) { ... }` for a macro that looks like a bare block. The constants in it are kept apart from those around it.
- Try an array of one, `short life[1];`, where two cases of a `switch` end in a shared store and the offset is loaded twice.
- Try one flat array for two vectors in a struct, `long path[6];`, where a copy from one to the other keeps one address register.

These are habits of Panzer Dragoon's programmers. The next game's will be others, but the same differences matter.

## Open questions that Sega's programs answer in part
- **A routine with more than 250 uses loses its inlining too**: it is read again and only its expressions are worked on, so `#pragma inline` has no effect in it. Where the game's code is on the stack
  and yet has a helper's body in place, the helper was a macro.
- **The lone jump of a `switch`'s last case.** `if (c) x; break; }` at the end: our rule keeps the `break` as a jump of its own that the `bf` goes to, `store / L: bra end / nop`, as
  14 routines of the game have it. `SMG2_Enemy4Set` and `SMLN_LineScrollAct` are written that way too and have `bf end / ... / bra end / store`. In `SMLC_PlayerAct`, `if (a) { ...; if (b) x; } break; }`,
  the outer branch goes to the end and the inner one to the lone jump. In the game's C the first form has been written with the `break` inside the braces, which may not be how it was.
- **`bt L / bra far / nop / L:` or `bf far`.** The longest direct branch is 246 bytes forward in Sega's programs and 252 in the game, 252 back in both; the shortest one by `bra` whose target isn't
  just a jump is under 190. The compiler goes by an estimate of the size that we don't have exactly.
- **`*p++ = v`** in front of inline `set_imask`: `mov.l r6,@r4 / ... / add #4,r4` in seven routines (`SMV2_FilMem32`), ours copies the pointer first.
- Many differences of one instruction's place in these programs follow from an earlier one that is two bytes long: the scheduler goes by the address. Look at the first difference of a routine only.
