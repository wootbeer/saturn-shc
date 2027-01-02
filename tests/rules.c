/* one routine for each of the clearer rules; tests/run.py compares what they become with rules.txt */
extern short table[];
extern long total, _divls(), other();
typedef struct { long a, b; char c, d; } Pair;

void read_table(int i, int *to) { *to = table[i >> 6]; }            /* the table's address is added, not used as an index */
long half(long x) { return x / 2; }                                 /* only a division by 2 is done in place */
long quarter(long x) { return x / 4; }                              /* this one calls the library */
int masked(int x) { return (x & 4) == 4; }                          /* the 4 goes to a register */
int times_ten(int x) { return x * 10; }                             /* (x << 1) + (x << 3) */
void copy(long *to, long *from) { *to = *from++; to++; *to = *from; }  /* through r1 */
void set(Pair *p) { p->c = 1; p->a = p->b; }                        /* bytes with a displacement only from r0 */
void count(int n, char *p) { while (n--) *p++ = 0; }                /* a copy of n is tested */
int jumps(long *a, long *b)                                         /* the slot of the second jump is filled */
{
    int k;

    if (*a >= 0) {
        if (*b >= 0) k = 0;
        else {
            *b = -*b;
            k = 2;
        }
    } else {
        *a = 9;
        k = 4;
    }
    if (*a > *b) k++;
    return k;
}
int which(int n)                                                    /* the comparisons stand behind the cases */
{
    switch (n) {
    case 1: return other(3);
    case 5: return other(1);
    case 9: return other(7);
    }
    return 0;
}

/* a number first used in an inlined routine is loaded before the whole of it; (x & 15) == 1 compares with an immediate */
extern struct { short what; char side, volume; } queue[];
extern short last;
extern long flag, state;
extern unsigned char where;
#pragma inline(put)
void put(int what)
{
    queue[last].what = what;
    queue[last].side = 0;
    queue[++last].what = -1;
}
void inlined_zero(long *p) { if (flag == 0) { put(3); p[0] = 0; p[1] = 0; } }
void other_constant(void) { if ((where & 15) == 1) state = 1; }

/* what is only stored doesn't go through the register that its address was in */
void copy_third(long **a, long *to) { *to = (*a)[2]; }
/* dt stands before its branch; the value of *p++ that is only tested goes to r3 */
void copy_sixteen(long *from, long *to)
{
    int n = 16;

    do {
        *to = *from;
        to++;
        from++;
    } while (--n);
}
int length(char *s)
{
    int n = 0;

    while (*s++ != 0) n++;
    return n;
}
/* a pointer stepped back isn't joined with the store after it */
extern struct { char *to; long count; } out;
void put_char(char c) { *out.to++ = c; out.count++; }
/* one block has both zeros, and every way leads there: no reason to load them at the entry */
void clear_two(long *p, long n) { p[0] = n; put(5); p[1] = 0; p[2] = 0; }

/* an array's element out of reach has its address added up, a plain member is read by @(r0,rN) */
typedef struct { short p[13], at[8], m; short bend[9], turn[8]; } Beast;
void element(Beast *b, short *to) { to[0] = -b->at[3]; }
void member(Beast *b, short *to) { to[0] = -b->m; }
/* counting down, the shared index is stepped */
void straighten(Beast *b) { int i; for (i = 7; i >= 0; i--) { b->bend[i] = 0; b->turn[i] = 0; } }
/* the register of a table's address isn't chosen again for the call */
extern long places[];
void of_table(Beast *b) { other(places[b->p[2]]); }
/* a struct is copied by _quick_mvn */
typedef struct { long v[5]; } Five;
void copy_five(Five *a, Five *b) { *a = *b; }
/* the last case only breaks: it is compared, but there is no branch */
extern long done;
void last_breaks(Beast *b) { switch (b->m) { case 0: done = 1; break; case 1: break; } done = 2; }
/* a mask stays a mask */
unsigned long low_half(unsigned long *p) { *p &= 0xffff; return p[1] & 0xffff; }
/* x > -1 is x >= 0 with a constant 0, which may be in a register; x >= 0 is cmp/pz */
void from_nought(long *p, long n) { p[0] = 0; other(n); p[1] = 0; if (p[2] > -1) other(0); if (p[3] >= 0) other(1); p[4] = 0; }
/* the shared value is copied from a scratch register */
void square(long *p) { p[2] = put_together(p[0] , p[0]) + put_together(p[1], p[1]); }
/* the pointer goes to r3 even where r3 was used last; a product by a constant is mul.l */
typedef struct { short *flags; long far; short time; } Shot;
void mark(Shot *s) { switch (s->time) { case 0: *s->flags |= 4; break; case 1: s->far = -94 * s->time; } }
/* a jump to the joined ends has an empty slot where r0 already holds what they begin with */
typedef struct { char far[200]; long first, second; } Far;
extern Far *plane;
void set_far(long which, long value)
{
    switch (which) {
    case 1: plane->first = plane->first & 0xfff80000 | value; break;
    case 2: plane->second = plane->second & 0xfff80000 | value; break;
    case 3: plane->first = value; break;
    case 4: plane->second = value; break;
    }
}
/* what a shift makes isn't used by the next instruction if there is another */
void shift(short *to, long a, long b, long c) { to[0] = (a >> 1) + 5; to[1] = b >> 1; to[2] = c; }
/* a routine that never returns saves the registers all the same; and a mask of 0 is put in with `or #0,r0` */
extern void work(long n);
void forever(long n) { while (1) { n++; work(n); } }
void let_all(void) { _builtin_set_imask(0); }
/* what is dead at the jump to a switch's comparisons may be in r1: the jump doesn't keep it for itself */
extern long *options_at; extern char options_changed;
void options(long *p)
{
    long *to = options_at, what, value;
    while ((what = *p++) != 0) {
        value = *p++;
        switch (what) {
        case 0x21: to[1] = value << 7; options_changed = 1; break;
        case 0x22: to[2] = value << 1; options_changed = 1; break;
        case 0x23: to[3] = value; break;
        case 0x24: to[4] = value; break;
        }
    }
}

/* three rounds, written out: no loop is left */
extern void hang(long *to, long *what);
void hang_three(long **p)
{
    int k;
    for (k = 1; k < 4; k++) hang(p[0], p[k]);
}
