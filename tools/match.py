"""Compiles routines from C and compares each with a game's own, instruction by instruction, constants and addresses included.

  python tools/match.py FILE.c PROGRAM BASE SYMBOLS [ROUTINE...] [+OPTION...] [NAME=VALUE...] [profile=NAME]

  PROGRAM   the game's program file, such as 1ST_READ.PRG
  BASE      the address it is loaded to, such as 06004000
  SYMBOLS   lines "06005100 name"; # starts a comment. A name can also say where it is itself: sub_06005100, ram_06076AAC
  ROUTINE   shows it side by side, ours on the left
  (a line "compiler: NAME=VALUE..." in the file: settings for it alone)
  +speed +nospeed +size +inline=12: how to compile; without one, what the file's line "shc: ..." says, or -speed
  NAME=VALUE, profile=NAME: settings of the compiler, see profiles.py

A routine ends where its code does. One with a jump table ends where the next name in SYMBOLS begins. "code": the same instructions, constants and addresses.
"bytes": all of it, also where the constants are. SHC_DIR: the compiler that shcbuild.py makes, SHC_RUN: what runs it, such as wibo.
"""
import glob,os,re,signal,sys
import sh2
import shcfit as F
from profiles import PROFILES
from shcfit import JUMPS,Listing,same,trim


class Game:
    """A program and its names. Whoever knows more of where its code is can replace theirs()."""
    def __init__(s,data,base,names): s.data=data; s.base=base; s.names=names
    def where(s,n):
        if n in s.names: return s.names[n]
        m=re.search(r'_([0-9A-Fa-f]{8})$',n)
        return int(m[1],16) if m else None
    def half(s,a): return int.from_bytes(s.data[a-s.base:a-s.base+2],'big')
    def long(s,a): return int.from_bytes(s.data[a-s.base:a-s.base+4],'big')
    def bytes(s,a,n): return s.data[a-s.base:a-s.base+n]
    def end(s,a):
        """where the code that a routine can get to ends; None if it has a jump table"""
        seen=set(); todo=[a]
        while todo:
            k=todo.pop()
            while k not in seen and s.base<=k<s.base+len(s.data):
                seen.add(k); i=sh2.decode(s.half(k),k)
                if i is None: break
                if i.text.startswith('braf'): return None
                if i.kind in('bra','bt','bf','bts','bfs') and i.target is not None: todo.append(i.target)
                if i.kind=='bra' or i.text.startswith(('rts','jmp','rte')): seen.add(k+2); break
                k+=2
        return max(seen)+2
    def theirs(s,a):
        """a routine of the game as instructions, with what its constants are"""
        z=min(min((x for x in s.names.values() if x>a),default=1<<32),s.end(a) or min(a+0x2000,s.base+len(s.data))); pool=set(); out=[]; to={}
        for k in range(a,z,2):
            if k in pool: continue
            i=sh2.decode(s.half(k),k)
            if i is None: continue
            if i.kind in('pcl','pcw'): pool.update(range(i.target,i.target+(4 if i.kind=='pcl' else 2),2))
            out.append((k,s.text(i,a,z)))
            if i.kind in JUMPS and a<=i.target<z: to[k]=i.target
        return Listing(trim(out),to)
    def text(s,i,a,z):
        if i.kind=='pcl': return i.text.format('=%08x'%s.long(i.target))
        if i.kind=='pcw': return i.text.format('=%04x'%s.half(i.target))
        if i.kind=='bsr' or i.kind=='bra' and not a<=i.target<z: return i.text.format('%08x'%i.target)
        return i.text if i.target is None else i.text.format('')


def ours(o,name,a,z,where,base):
    """the same of a compiled one, and its bytes with the addresses filled in"""
    raw=bytearray(o.b); out=[]; to={}; starts=sorted(o.names)
    def place(t):
        """the game's address for one of ours in the file"""
        r=max((s for s in starts if s<=t),default=0); return where(o.names.get(r,'')) and where(o.names[r])+t-r
    for r,v in o.rel.items():
        m=re.match(r'(.*?)(?:\+([0-9a-f]+))?$',v); add=int(m[2] or '0',16)
        x=place(add) if m[1]=='P' else where(m[1]); raw[r:r+4]=((x or 0)+(add if m[1]!='P' else 0)&0xffffffff).to_bytes(4,'big')
    k=a
    while k<z:
        if k in o.pool: k+=2; continue
        i=sh2.decode(o.w[k//2],k)
        if i is None: k+=2; continue
        t=i.text
        if i.kind in('pcl','pcw'): n=4 if i.kind=='pcl' else 2; t=t.format('='+bytes(raw[i.target:i.target+n]).hex())
        elif i.kind=='bsr' or i.kind=='bra' and not a<=i.target<z: t=t.format('%08x'%(place(i.target) or 0))
        elif i.target is not None: t=t.format('')
        if i.kind in JUMPS and a<=i.target<z: to[k]=i.target
        out.append((k,t)); k+=2
    return Listing(trim(out),to),bytes(raw[a:z])


def prepare(folder,sources):
    """the sources, and the headers, in the place where the compiler looks"""
    d=F.W+'/src/'+folder; os.makedirs(d,exist_ok=True)
    for p,f in {d+'/'+os.path.basename(f).lower():f for f in glob.glob(F.T.STD+'/*.h')+list(sources)}.items():
        b=open(f,'rb').read()       # the last of a name counts; others may be compiling here, so nothing is ever half written
        if not os.path.exists(p) or open(p,'rb').read()!=b:
            t='%s~%d'%(p,os.getpid()); open(t,'wb').write(b); os.replace(t,p)


OFF=set()          # routines that agree only when the scheduler takes them to be two bytes further


GIVEN=set()     # what the command line sets
def match(path,game,folder,env,opts=None,default=('-speed',)):
    """{name: (likeness, instructions, same code, same bytes, ours, the game's, address)}, or what the compiler says. After prepare()"""
    name=os.path.splitext(os.path.basename(path))[0].lower(); text=open(path,encoding='latin1').read(); where=game.where; placed={}
    if opts is None: q=re.search(r'shc: (.*?)(?:\*/|\n)',text); opts=q[1].split() if q else list(default)
    q=re.search(r'compiler: (.*?)(?:\*/|\n)',text)      # NAME=VALUE...: what is different for this file. The command line goes first
    if q: env=dict(env,**{k:v for k,v in (x.split('=') for x in q[1].split()) if k not in GIVEN})
    opts=['-cpu=sh2','-optimize=1']+list(opts)+['-define=_SH']; at={}
    def look(o,n,a,z,g):
        y=game.theirs(g); x,b=ours(o,n,a,z,lambda q: placed.get(q) or where(q),0)
        for k,own in o.own.items():     # a file's own constants, such as a local array's first values: where the game has the same ones
            if k in placed or not own or not any(own): continue
            for p,q in zip(x,y) if len(x)==len(y) else ():
                p=re.search('=([0-9a-f]{8})',p); q=re.search('=([0-9a-f]{8})',q)
                if p and q and int(p[1],16)<len(own) and game.base<=int(q[1],16)-int(p[1],16)<game.base+len(game.data)-len(own)+1 and \
                   game.bytes(int(q[1],16)-int(p[1],16),len(own)).rstrip(b'\0')==own.rstrip(b'\0'): placed[k]=int(q[1],16)-int(p[1],16); return look(o,n,a,z,g)
        return 1.0 if x==y else F.like(x,y),len(y),same(x,y),same(x,y) and b.rstrip(b'\0\t')==game.bytes(g,len(b)).rstrip(b'\0\t'),x,y,g
    for turn in range(8):
        s=F.compile_(folder,name,env,opts,at); o=F.ours(s,at)
        if o is None: return s[:600]
        A=sorted(o.names); new=dict(at); R={}
        for a,z in zip(A,A[1:]+[len(o.b)]):
            n=o.names[a]; g=where(n)
            if g is None: R[n]=(0,0,False,False,[],[],0); continue
            R[n]=look(o,n,a,z,g); new[n]=at[n]^2 if n in at and (a-g)%4 else at.get(n,32+g%4)
        if new==at: break
        at=new
    # behind constants the compiler can be two bytes off about where a routine starts, and it schedules by that
    s=F.compile_(folder,name,dict(env,ASM_OLD_ISSUE=str(int(env.get('ASM_OLD_ISSUE','0'))^1024)),opts,at); o=F.ours(s,at)
    for a,z in zip(A,A[1:]+[len(o.b)]) if o and sorted(o.names)==A else ():
        n=o.names[a]; g=where(n)
        if g is None or R[n][2]: continue
        r=look(o,n,a,z,g)
        if r[0]>R[n][0]: R[n]=r; OFF.add(n)
    return R


def show(R,want,tot):
    for n,v in R.items():
        tot[0]+=1; tot[1]+=v[2]; tot[2]+=v[3]
        if n in want: F.side(n,v)
        print('  %08X %.2f %4d %s %s'%(v[6],v[0],v[1],'bytes' if v[3] else 'code ' if v[2] else '     ',n))


def settings(a,profile):
    """from the command line: the settings, the options, and what is left of it"""
    for x in a:
        if x.startswith('profile='): profile=x[8:]
    if profile not in PROFILES: sys.exit('no such profile; there are: '+' '.join(PROFILES))
    env=dict(PROFILES[profile]); env.update(x.split('=',1) for x in a if '=' in x and x[0]!='+' and not x.startswith('profile='))
    GIVEN.update(x.split('=',1)[0] for x in a if '=' in x)
    return env,['-'+x[1:] for x in a if x[0]=='+'] or None,[x for x in a if '=' not in x and x[0]!='+']


if __name__=='__main__':
    signal.signal(signal.SIGPIPE,signal.SIG_DFL); env,opts,a=settings(sys.argv[1:],'panzer')
    if len(a)<4: sys.exit(__doc__)
    path,program,base,sy=a[:4]; names={}
    for l in open(sy,encoding='utf-8'):
        p=l.split('#')[0].split()
        if len(p)>1: names[p[1]]=int(p[0],16)
    game=Game(open(program,'rb').read(),int(base,16),names); folder='match'
    here=os.path.dirname(os.path.abspath(path)); prepare(folder,[path]+glob.glob(here+'/*.h'))
    R=match(path,game,folder,env,opts); tot=[0,0,0]
    if isinstance(R,str): sys.exit('does not compile: '+R)
    show(R,a[4:],tot); print('%d routines, %d with the same code, %d with the same bytes'%tuple(tot))
