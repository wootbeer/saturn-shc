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
