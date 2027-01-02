# saturn-shc

Hitachi's C compiler for the SH-2 (**SHC**), as it was in **1994**, for decompiling Sega Saturn games. Nobody has found that compiler. This makes one that
behaves like it: a later version, SHC 5.0 Release 26 of 1998, changed rule by rule until its output is what the old one wrote.

How near it is:
- **Sega's library of 1994** (source and Hitachi's output are both known): 369 of 509 routines have the same code, 266 of them to the byte. SHC 5.0
  unchanged gets about 43.
- **Panzer Dragoon** (March 1995), where the C has to be written first: 290 of the first 378 routines.

## Is it any use for my game?
| The game was built with | |
|---|---|
| SHC, about 1994 to 1995 | the best case. Start with the profile `panzer` or `sega-library` |
| a later SHC, before 5.0 | likely nearer than 5.0, but some rules may have to be switched off. Not tried yet: tell us |
| SHC 5.0 or later | use that one |
| GCC, or assembly | no use |

Signs of SHC: no frame pointer; constants shared by several routines and standing between them; registers saved in between other instructions;
temporaries from `r3` down; `switch` as `cmp/hs`, `mova`, `mov.w @(r0,r1),r0`, `braf r0`. GCC uses `r14` as a frame pointer and saves its registers first.
Careful: Sega's libraries in the game can come from another compiler than the game's own code.

## What isn't here
No program of Hitachi's or Renesas', no Sega code and no game. You fetch the base yourself, and `shcbuild.py` changes it:
- [gibletto/shc-5r26-decomp-sf3](https://github.com/gibletto/shc-5r26-decomp-sf3): four stages of SHC 5.0 Release 26 as C. This project would not
  exist without it. It has no licence that we know of, so it is only read from your clone. **`tools/shcbuild.py` quotes short pieces of its source, to say
  where each change goes. Those pieces are its authors', not ours, and our licence does not cover them.**
- SHC 5.0 Release 26 itself, which that project's `setup.py` fetches from decomp.me's archive.

## Setting it up
On Linux, or Windows with WSL. Debian and Ubuntu:
```bash
sudo apt install python3 git gcc-mingw-w64-i686 binutils-sh-elf
```
[wibo](https://github.com/decompals/wibo) runs Hitachi's Windows programs. The i686 build of version 1.3.0 is what we use; put it anywhere and make it executable.

Fetch the base and let it unpack Release 26:
```bash
git clone https://github.com/gibletto/shc-5r26-decomp-sf3 ../shc-5r26
```
```bash
python3 ../shc-5r26/tools/setup.py
```
Build the changed compiler into `build/shc` (about a minute with four processors):
```bash
python3 tools/shcbuild.py ../shc-5r26 build/shc
```
Say where things are:
```bash
export SHC_DIR=$PWD/build/shc/bin SHC_RUN=/path/to/wibo
```
And see whether it does what it should:
```bash
python3 tests/run.py
```

## Using it
See what some C becomes:
```bash
python3 tools/shc.py tests/rules.c +speed
```
Compare your C with a game. The file of names has lines such as `060077BE do_copies`:
```bash
python3 tools/match.py copy.c 1ST_READ.PRG 06004000 symbols.txt +speed +inline=12
```
Each routine gets a likeness, and `code` or `bytes` if it is the same. Add a routine's name to see it side by side with the game's.
Constants that a file has for itself, such as the first values of a table inside a routine, are compared with the game's as well.

### A new game
1. Take a few small routines that call little and have a loop or an `if`. Write the C, compare.
2. Find the options first: `+speed`, `+nospeed` or `+size`, and `+inline=`. They are the same for whole files, usually for the whole game.
3. If the C can't be the reason for what still differs, try the settings: `NAME=VALUE` after the command. [docs/RULES.md](docs/RULES.md) has what each is about.
4. Put what fits into `tools/profiles.py` under your game's name. Changes to the rules are welcome too, with what they gain and lose.

If your project knows better where the game's code is, use `tools/match.py` as a module and replace `Game.theirs`, as
[panzerdecomp](https://github.com/wootbeer/panzerdecomp) does in its own `tools/match.py`.

### Measuring with Sega's library
Needs SBL with source and `.LIB` files in Hitachi's format, from the Saturn developer disc of June 1995:
```bash
SBL_DIR=/path/to/SEGALIB python3 tools/shcfit.py
```

## What is what
| | |
|---|---|
| `tools/shcbuild.py` | all the rules, and the build |
| `tools/profiles.py` | the settings that fit each known compiler |
| `tools/shc.py` | C to assembly |
| `tools/match.py` | your C against a game |
| `tools/shcfit.py` | against Sega's library: the score |
| `tools/sdkfit.py` | against Sega's sample programs: the same |
| `tools/shctest.py` | which of Sega's routines are in a game |
| `tools/sysrof.py`, `tools/sh2.py` | Hitachi's library files, SH-2 instructions |
| `tests/` | small C with the assembly it should give |
| [docs/RULES.md](docs/RULES.md) | what the old compiler did differently, how that is found, how to write C for it |
| [docs/MEASURED.md](docs/MEASURED.md) | how near it is, step by step |
| [docs/SEARCH.md](docs/SEARCH.md) | where the real one was looked for. **If you have an SHC older than 5.0, please open an issue** |

## Thanks
gibletto and everyone behind the SHC 5.0 sources; reshaped's kodachi and shckit; blythos' atolm (Panzer Dragoon Saga), for the
search for the compiler; decomp.me; decompals' wibo.

Our own part is under the MIT license: see [LICENSE](LICENSE). It doesn't cover the lines quoted from the base, see above.
