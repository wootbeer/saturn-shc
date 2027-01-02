# The search for the compiler itself

Panzer Dragoon (March 1995) is the example here.

It is Hitachi's SHC, not GCC, which other Saturn games used. Signs: no frame pointer, constants shared by several
routines, registers saved between other instructions, temporaries from `r3` down, and `switch` as `cmp/hs` / `mova` /
`mov.w @(r0,r1),r0` / `braf r0` with the table at the end of the routine.

The disc is dated 2 March 1995, so the version is 1.x to 2.x. **None before 5.0 (1996) was found.** Looked at: decomp.me's
archive, archive.org, and Sega's developer discs of May, June and November 1994, March, June and November 1995 and March
and June 1996 (the last incomplete). They have SHC's manuals, listings and libraries (Ver. 1.0, 1.02), but not the compiler.

Also looked at and not it: Cygnus GCC 2.7-96q3 for the Saturn (a GNU compiler; its `.A` libraries are GCC's too), and an SHC
5.0 Release 31 of November 1998, file for file the one measured below.

SHC's manual for Ver. 2.0 (ADE-702-095, file of January 1995, linked from SaturnSDK's documentation repository) has only `optimize = 0 | 1`:
no `cpu`, `speed`, `nospeed` or `macsave`. Sega's makefiles use `-cpu=sh2`, `-speed` and `-nospeed`, so the SHC they were written for is newer than that.

SSSDK 12.2 is GCC 12.2 and nothing else.

**A lead: the first release of Duck's TrueMotion S Developer Disk for the Saturn, from about January 1995.** Release 1c (April 1995) has no
compiler, but its notes say that release 1b (1 March 1995) removed the folders `\GCC` and `\HITACHI`, and its older text still lists
"HITACHI - Hitachi Toolset for Hitachi SH2". Not found on archive.org or Hidden Palace, which has a page for a disc of 8 December 1995.
What 1c does have:
- Sega's libraries of August to November 1994, stamped by SHC. All 106 modules are those of the June 1995 disc, so no new test.
- `SMP_PAD.OBJ`, by SHC of 31 January 1995, and a source a little newer than it: good for habits, not for a score. Two `and #15,r0` in
  a row stay in it (`set_imask(get_imask())`), ours merges them.
- how an outside developer called SHC then: `shc /op=1 /cpu=7600`, with no `speed` or `nospeed`.

**A better test than the game alone:** the libraries on the June 1995 disc are SHC's own output, and their source is beside them.
`SEGA_GFS.LIB` (header date 14 November 1994) has 18126 of its 37635 bytes in the game, in runs of 16 or more; `SEGA_GFS.LIB` of
February 1996 has 2323 of 39171. So the 1995 one comes from the game's compiler or a near relative. Where the game's GFS is of
another version than the source, the library can still agree with it. `SEGA_CDC.LIB` and `SEGA_DMA.LIB` are alike in this.
`tools/sysrof.py` reads these files (Hitachi's SYSROF format).

## What is known
Not found by anyone so far. What is known, partly from atolm's `docs/FINDING_THE_COMPILER.md` and `docs/FINDINGS/shc_acquisition_hunt.md`:
- Ver. 2.0 is of March 1994, 4.1B of 1 February 1998, 5.0 of December 1998. Nothing dates the ones between. Any before 5.0 is worth having.
- There was a **Ver. 3.0B**, and Saturn developers used it: in Sega's developer FAQ (`ssddv25/segahtml/faq/prog/p07_10.htm` in
  luckyseoul/saturn-docs) somebody changed to it and their IP no longer booted. The FAQ's own line for the Saturn is
  `shc -CPU=7600 -def=_SH /i=segalib\include /optimize=1 /speed sample.c` (`faq/devl/p04_10.htm`).
- That FAQ entry also dates a change: from 3.0B on a global that a loop waits for is kept in a register unless it is `volatile`.
- The Ver. 4 manual (1997, bitsavers and archive.org) has options that the one of 2.0 hasn't. Sega's build files of 1994 use some of them already
  (`/CP=76`, `/SP`, `/NOSP`), so the compiler is newer than the 2.0 manual. Its listings are too short to tell 4 from 5.0: ours makes the same code
  from its example `multipli`, but for the multiplication, which it does for an SH1.
- luckyseoul/saturn-docs (Sega's discs and FAQ) has no Hitachi compiler either. Its `files/compiler.rar` has the 2.0 manual.
- atolm counted 417 function starts of Hitachi's kind in Panzer Dragoon 1 and 14 of the other, and found none of Sega's compiled modules
  in it. It has documented faults of 4.1B to 5.1C only.
- Hitachi's headers say nothing about the version: `stdio.h` has "SH SERIES C Compiler Ver. 1.0, Copyright (c) 1992" in the Dreamcast's
  SDK too, so 5.x still came with it. Look at what the compiler itself or a listing says.
- It came on floppy disks, DAT or cassette until July 1998. An object it makes is SYSROF; one that makes ELF is too new.
- A disc of Hitachi's own workshop (HEW) is no use, the first came with 5.1.
- The oldest in archive.org's `NaomiSDK` is 5.0 Release 10. Hitachi's old download pages have 5.1 only.
- Sega's developer discs have Hitachi's libraries, manuals and objects, not the compiler. The one hint against that: the TrueMotion 1c
  disk's notes speak of a `\HITACHI` folder with tools in the release before it.
- `SHERRY.EXE` (32X kit, May and June 1994) is called a C compiler on retroreversing.com. It is an SH assembler and simulator of 1993.
- The 32X kit's `HITACHI/TUTORIAL/SH7030/HITACHI/TEST.LST` (8 February 1994) is a listing by "SH SERIES C Compiler (Ver. 1.0)", made on a
  PC in `C:\SHC` by someone who wrote it for Hitachi (HMSI). Small and with an earlier compiler than the libraries', but its output.
- **Sega's finished sample programs are a second reference**, besides the library: C source and `.ABS` side by side, all with `/SP`, the speed option that games used and the library's
  `GFS`, `STM` and `DMA` don't. The stamps in the files (`C_SH` and a date) say when each part was compiled:
  - June 1995 disc, `SATURN/SBL/HITACHI/SEGAGAME/SMP.ABS` and `SEGASMP/ABS`: **2 to 7 December 1994**. `tools/sysrof.py` reads every source file's code out of them by name. How near our settings come is in
    MEASURED.md. So this is the compiler that the adapted one imitates.
  - The Movie Tools disc (L17-1000, 31 October 1995), `CINEPAK/SBL/SEGASMP/CPK`: 27 October 1995. There it's the other way round: 5.0 makes .75, the settings of 1994 .54. Hitachi changed
    the code it makes between the two dates; a compiler of late 1995 would be of less use for a game of 1994 than these settings.
- **A lead: a complete copy of Ver. 2.0D exists.** Susurrous wrote on SegaXtreme on 30 October 2026 that they had recovered 2.0D and 5.0 Release 31, and were still looking for 3.x
  to 4.x for Panzer Dragoon Saga ([the thread](https://segaxtreme.net/threads/wtb-e7000pc-and-sh2-pod-for-sega-saturn-sophia.24271/post-201602)). Not seen by us, and not public as far
  as a search shows. For games of 1994 and 1995 it is the nearest known. The manual of 2.0 has no `cpu` and no `speed`, which Sega used in 1994, so either 2.0D has them or the
  compiler we imitate lies between it and 3.0B. To tell: whether `SHC.EXE` takes `/cpu=7600 /speed`, and what it makes of SBL's source (`tools/shcfit.py`).
- Also looked at, no Hitachi compiler: Sega's developer disc of November 1996 (PSY-Q's `ASMSH.EXE` and GNU tools only; the archives inside it weren't all opened).
- Also looked at, no Hitachi compiler: the SGL Tool Kits (L15-1000, April 1995; L15-1001, April 1996), the Graphic and Sound Tools for Macintosh (N16-1000), the Developer's Documentation
  (A19-1000, 1996) and the Developer Tool Kit (L21-1000, September 1997). They come with GCC. The last one's manual asks for "SHC Ver. 3.0G or later", bought from Hitachi.
