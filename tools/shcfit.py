"""How close is an SHC to the one that made Sega's library of 1994? Compiles the library's source with it and compares each
routine with the library Sega shipped, which the old SHC made from that source in 1994. Library and source are both on the
June 1995 developer disc.

  python tools/shcfit.py [NAME=VALUE...] [+OPTION...] [@FILE...] [ROUTINE...]

  NAME=VALUE  a setting of the rebuilt SHC (tools/shcbuild.py). What isn't named is as in FIT in profiles.py; NONE=1: all off
  +OPTION     one more option for the compiler, such as +speed
  @FILE       only the source files with that in their name, such as @GFS_TRN
  ROUTINE     shows it side by side, ours on the left. @ alone: a line per routine
  order       only blocks that have the same instructions as Sega's: how many have them in the same order (order+: shows the others)
  try NAME=VALUE...   after the rest: tries each alone on top of it, and lists what each gains and loses

SBL_DIR: SBL's SEGALIB folder. SHC_DIR: the folder with SHC.EXE, or a native shc. STD_DIR: the C library's headers, tools/stdinc if not named. SHC_RUN: what runs a Windows
program here, such as wibo. SHC_WORK: where to work and keep results, build/shcfit if not named. See README.md.
"""
import bisect
import sys,os,re,subprocess,glob,struct,shutil,hashlib,difflib,json,itertools
from concurrent.futures import ThreadPoolExecutor
import sh2,sysrof,shctest as T
W=os.environ.get('SHC_WORK') or os.path.join(T.ROOT,'build','shcfit')
# options as in Sega's makefiles
FOLDERS={'CMP':'','CSH':'-speed','DBG':'-speed','DMA':'-nospeed','DSP':'-speed','GFS':'','MEM':'-speed','MTH':'-speed','SCL':'-speed','SND':'-nospeed','SPR':'-speed','STM':''}
DEFAULT='-nospeed'          # where Sega names neither
from profiles import RULES,FIT
SHOW=''


JUMPS=('bra','bt','bf','bts','bfs')
def trim(out):
    while len(out)>1 and out[-1][1]=='nop' and not out[-2][1].startswith(('rts','bra','jmp','bsr','jsr')): out.pop()
    return out


class Listing(list):
    """instructions as text; jumps: for each jump inside the routine, which instruction it is and which it goes to"""
    def __init__(s,at,to):
        """at: [(address, text)], to: {address: target}"""
        list.__init__(s,[x for _,x in at]); A=[k for k,_ in at]; s.jumps=[(i,bisect.bisect_left(A,to[k])) for i,k in enumerate(A) if k in to]


def same(x,y): return list(x)==list(y) and x.jumps==y.jumps


class Code:
    """A module's code: words, where relocations are (address: name, or section and offset), and its routines."""
    def __init__(s,b,rel,names,own=None):
        s.own=own or {}                 # what its other sections hold: constants, data
        s.b=bytes(b); s.rel=rel; s.w=struct.unpack('>%dH'%(len(b)//2),s.b[:len(b)//2*2]); s.names=names
        s.pool=set()                    # where literals are: a routine's can lie in the middle of a later one
        for k in range(0,len(s.w)*2,2):
            i=None if k in s.pool else sh2.decode(s.w[k//2],k)
            if i and i.kind in('pcl','pcw'): s.pool.update(range(i.target,i.target+(4 if i.kind=='pcl' else 2),2))
        s.pool.update(k for k in range(2,len(s.w)*2,4) if s.w[k//2]==0 and k+2 in s.pool and k not in s.pool)     # what aligns them
    def routine(s,a,z):
        """instructions as text, literals in the place of their labels; and the bytes, without what the linker fills in"""
        pool=s.pool; out=[]; to={}; k=a
        def lit(t,n):
            if t in s.rel: return str(s.rel[t])
            return '#'+s.b[t:t+n].hex() if t+n<=len(s.b) else '?'
        ends=False
        while k<z:
            if k in pool: k+=2; continue
            i=sh2.decode(s.w[k//2],k)
            if i is None: out.append((k,'.word %04x'%s.w[k//2])); k+=2; continue
            if i.kind in('pcl','pcw'): n=4 if i.kind=='pcl' else 2; t=i.text.format(lit(i.target,n))
            elif i.target is not None: t=i.text.format('' if i.kind!='bsr' else s.names.get(i.target,'?'))
            else: t=i.text
            if i.kind in JUMPS and a<=i.target<z: to[k]=i.target
            out.append((k,t)); k+=2
        while out and out[-1][1] in('nop','.word 0000') and len(out)>1 and not out[-2][1].startswith(('rts','bra','jmp','bsr','jsr')): out.pop()
        raw=bytearray(s.b[a:z])
        for r in s.rel:
            if a<=r<z: raw[r-a:r-a+4]=b'\0'*4
        return Listing(out,to),bytes(raw)


def target(m):
    sec=[i for i,(n,b) in enumerate(m.sections) if n.endswith('_P')][0]; b=m.sections[sec][1]; rel={}; starts=set()
    for r in m.relocs:
        if r.section==sec:
            v=int.from_bytes(b[r.address:r.address+4],'big')
            if r.external: rel[r.address]=m.imports[r.index][1:]+('+%x'%v if v else '')
            else:
                rel[r.address]='%s+%x'%(m.sections[r.index][0][-1],v)
                own=[n for s,a,n in m.exports if s==r.index and a==v]
                if own: rel[r.address]=own[0][1:]
    names={a:n[1:] for s,a,n in m.exports if s==sec}
    return Code(b,rel,names)


def togas(x,pads):          # the gap before a routine that SHC_ALIGN_FILE moved is listed as .ALIGN
    x=re.sub(r'\.ALIGN +\d+[^\n]*(\n(?:\s*;[^\n]*\n|\s*\n)*_(\w+):)',lambda m:('.RES.W 1' if m[2] in pads else '.ALIGN 4')+m[1],x)
    return T.togas(x)


def headers(folder):
    d=W+'/src/'+folder; os.makedirs(d,exist_ok=True)
    for g in ([T.STD] if T.STD else [])+[T.LIB+'/INCLUDE']+([T.LIB+'/GFS'] if folder=='STM' else [])+[T.LIB+'/'+folder]:
        for f in glob.glob(g+'/*.[HhCc]')+glob.glob(g+'/*.COD')+glob.glob(g+'/*.PRG'):
            b=re.sub(rb'#\s*include\s*["<]([^">]+)[">]',lambda m:b'#include "'+m[1].lower().split(b'\\')[-1].split(b'/')[-1]+b'"',open(f,'rb').read().replace(b'\x1a',b''))
            p=d+'/'+os.path.basename(f).lower()
            if not os.path.exists(p) or open(p,'rb').read()!=b: open(p,'wb').write(b)
    return d


_id=None
def compiler():
    global _id
    if _id is None: _id=hashlib.md5(b''.join(open(f,'rb').read() for f in sorted([f for f in glob.glob(T.SHC+'/shc*') if os.path.isfile(f)]+glob.glob(T.STD+'/*.h')))).hexdigest()
    return _id


def included(d,name):
    """what a source includes, and what that includes, of what is in its folder"""
    out={}; todo=[name]
    while todo:
        for h in re.findall(rb'^\s*#\s*include\s*[<"]([^>"]+)',open(d+'/'+todo.pop(),'rb').read(),re.M):
            h=h.decode('latin1').lower()
            if h not in out and os.path.exists(d+'/'+h): out[h]=open(d+'/'+h,'rb').read(); todo.append(h)
    return out


def compile_(folder,name,env,opts,pads):
    """x.src of one file; kept by what went into it"""
    d=W+'/src/'+folder; inc=included(d,name+'.c'); own=() if folder in FOLDERS else tuple(inc[h] for h in sorted(inc)); size=os.path.getsize(d+'/'+name+'.c')+sum(len(b) for h,b in inc.items() if not h.endswith('.h'))
    key=hashlib.md5(repr((compiler(),folder,name,sorted((k,v) for k,v in env.items() if v!='0'),opts,sorted(pads.items()),open(d+'/'+name+'.c','rb').read())+own).encode()).hexdigest()
    keep=W+'/keep/'+key[:2]+'/'+key
    if os.path.exists(keep): return open(keep,encoding='latin1').read()
    t=W+'/run/%s.%d'%(key,os.getpid()); e=dict(os.environ,SHC_LIB=T.SHC,SHC_TMP=t,TMP=t,SHC_ALIGN_FILE='pads',**env); why=''
    for turn in range(8):               # wibo hangs now and then; a big file takes its time
        shutil.rmtree(t,ignore_errors=True); os.makedirs(t)
        for h in os.listdir(d):
            if not h.endswith('.c') or h==name+'.c': os.symlink(d+'/'+h,t+'/'+h)
        open(t+'/pads','w').write(''.join('%s %d\n'%q for q in pads.items() if q[1]))
        try: r=subprocess.run((T.RUN+[T.SHC+'/shc.exe'] if os.path.exists(T.SHC+'/shc.exe') else [T.SHC+'/shc'])+opts+['-code=asmcode',name+'.c'],cwd=t,env=e,capture_output=True,timeout=2+turn*(1+size//5000)+size//600)
        except subprocess.TimeoutExpired: why='hangs'; continue
        why=(r.stdout+r.stderr).decode("latin1"); why=" ".join(re.findall(r".*\([EF]\)[^\n]*",why)) or why[-300:]
        if os.path.exists(t+'/'+name+'.src'): break
        if '(E)' in why or '(F)' in why: break
    s=open(t+'/'+name+'.src',encoding='latin1').read() if os.path.exists(t+'/'+name+'.src') else 'FAIL '+why
    shutil.rmtree(t,ignore_errors=True); os.makedirs(os.path.dirname(keep),exist_ok=True)
    if why!='hangs': open(keep+'~','w',encoding='latin1').write(s); os.rename(keep+'~',keep)
    return s


def ours(src,pads):
    if src.startswith('FAIL'): return None
    t=W+'/run/as%x'%hash((src,os.getpid(),id(src))).__abs__(); os.makedirs(t,exist_ok=True); open(t+'/x.s','w').write(togas(src,pads))
    try:
        r=subprocess.run(['sh-elf-as','-big','--isa=sh2','-o',t+'/x.o',t+'/x.s'],capture_output=True,text=True)
        if r.returncode: return None
        subprocess.run(['sh-elf-objcopy','-O','binary','-j','.P',t+'/x.o',t+'/x.b']); b=open(t+'/x.b','rb').read()
        sy=[l.split() for l in subprocess.run(['sh-elf-nm','-n',t+'/x.o'],capture_output=True,text=True).stdout.splitlines()]
        pub=set(re.findall(r'\.EXPORT +_(\w+)',src))
        # names of data the library knows too: those that are exported
        data={}
        for q in subprocess.run(['sh-elf-objdump','-t',t+'/x.o'],capture_output=True,text=True).stdout.splitlines():
            q=q.split()
            if len(q)>=4 and q[-1][0]=='_' and q[-1][1:] in pub and q[-3][0]=='.': data.setdefault((q[-3][1],int(q[0],16)),q[-1][1:])
        names={int(p[0],16):p[2][1:] for p in sy if len(p)==3 and p[1] in 'tT' and p[2][0]=='_'}; rel={}
        sec={}
        for p in sy:
            if len(p)==3 and p[1] in 'dDbB': sec[p[2]]=int(p[0],16)
        for l in subprocess.run(['sh-elf-objdump','-r','-j','.P',t+'/x.o'],capture_output=True,text=True).stdout.splitlines():
            p=l.split()
            if len(p)==3 and p[1]=='R_SH_DIR32':
                n=re.sub(r'\+0x0*([0-9a-f]+)',lambda m:'+'+m[1],p[2]); a=int(p[0],16); add=int.from_bytes(b[a:a+4],'big')
                if n[0]=='.': n='%s+%x'%(n[1],add)
                elif add: n+='+%x'%add
                q=re.match(r'(\w)\+([0-9a-f]+)$',n)
                if q: n='_'+data.get((q[1],int(q[2],16)),'') if (q[1],int(q[2],16)) in data else n
                rel[a]=n[1:] if n[0]=='_' else n
        own={}
        for k in 'CD':
            if any(v[:2]==k+'+' for v in rel.values()):
                subprocess.run(['sh-elf-objcopy','-O','binary','-j','.'+k,t+'/x.o',t+'/x.'+k],capture_output=True)
                if os.path.exists(t+'/x.'+k): own[k]=open(t+'/x.'+k,'rb').read()
        return Code(b,rel,names,own)
    finally: shutil.rmtree(t,ignore_errors=True)


def pair(o,g):
    """[(name, our start and end, its start and end)]: what the library doesn't name (static) is found by its calls and its order"""
    A=sorted(o.names); B=set(g.names)
    for k,w in enumerate(g.w):
        i=sh2.decode(w,k*2)
        if i and i.kind=='bsr' and 0<=i.target<len(g.b): B.add(i.target)
    for v in g.rel.values():
        m=re.match(r'P\+([0-9a-f]+)$',v)
        if m: B.add(int(m[1],16))
    B=sorted(b for b in B if b==0 or b in g.names or True); at={n:a for a,n in g.names.items()}; out=[]
    fix=[(i,at[o.names[a]]) for i,a in enumerate(A) if o.names[a] in at]+[(len(A),len(g.b))]; pi,pa=0,0
    if fix[0][0]>0: fix=[(0,0)]+fix
    start={}
    for (i,a),(j,z) in zip(fix,fix[1:]):
        inner=[b for b in B if a<b<z]
        start[i]=(a,1)
        if len(inner)==j-i-1:
            for q,b in enumerate(inner): start[i+1+q]=(b,1)
        else:
            for q in range(i+1,j): start[q]=(None,0)
    start[len(A)]=(len(g.b),1)
    for i,a in enumerate(A):
        s=start[i][0]; e=start[i+1][0]
        if s is None or e is None: continue
        g.names.setdefault(s,o.names[a]); out.append((o.names[a],a,A[i+1] if i+1<len(A) else len(o.b),s,e))
    return out


AT={}              # where the library has a file's routines, modulo 4: the scheduler looks at that, so ours are put there too
def like(a,b):
    """2 * the longest common subsequence / the length of both. difflib's ratio() isn't that: it takes the longest run first, and a block
    elsewhere can halve it"""
    at={}
    for i,x in enumerate(a): at[x]=at.get(x,0)|1<<i
    full=(1<<len(a))-1; v=full
    for x in b: u=v&at.get(x,0); v=(v+u|v-u)&full
    return 2*(len(a)-bin(v).count('1'))/((len(a)+len(b)) or 1)


def one(job):
    folder,name,m,env,opts=job; key=folder,name; f=W+'/at/%s_%s'%key; g=target(m)
    if key not in AT: AT[key]=json.load(open(f)) if os.path.exists(f) else {}
    best=None; at=dict(AT[key])
    for turn in range(8):
        o=ours(compile_(folder,name,env,opts,at),at)
        if o is None: return best or (job,None)
        P=pair(o,g); R={}; off=0
        for n,a,z,s,e in P:
            A,x=o.routine(a,z); B,y=g.routine(s,e); equal=x==y or x.rstrip(b'\0\t')==y.rstrip(b'\0\t')
            R[n]=(1.0 if A==B else like(A,B),len(B),same(A,B),equal,A,B,s); off+=(a-s)%4!=0
        if best is None or off<best[2]: best=(job,R,off,(o,g,P))
        # what the compiler takes for the address isn't always what comes out: then it is told the other one
        new={n:at[n]^2 if n in at and (a-s)%4 else at.get(n,32+s%4) for n,a,z,s,e in P}
        if new==at: break
        at=new
        if turn: continue
        new={n:32+s%4 for n,a,z,s,e in P}
        if new==AT[key]: continue
        AT[key]=new; os.makedirs(W+'/at',exist_ok=True); q='%s.%d'%(f,os.getpid()); json.dump(new,open(q,'w')); os.replace(q,f)
    return best


def jobs(env,extra,files):
    out=[]
    for f,o in FOLDERS.items():
        ms={m.name.upper():m for m in sysrof.load(T.LIB+'/LIB/SEGA_%s.LIB'%f)}
        d=None
        for p in sorted(glob.glob(T.LIB+'/'+f+'/*.C')):
            n=os.path.basename(p)[:-2]
            if n not in ms or files and not any(q in n for q in files): continue
            d=d or headers(f)
            out.append((f,n.lower(),ms[n],env,['-cpu=sh2','-optimize=1']+(o or DEFAULT).split()+(['-define=_SH'] if f not in('CSH','MEM','CMP') else [])+extra))
    return out


def total(res):
    R={}
    for r in res:
        if r and r[1]: R.update({r[0][1]+':'+n:v for n,v in r[1].items()})
    n=sum(v[1] for v in R.values()) or 1
    return R,'likeness %.4f, the same code %d, the same bytes %d of %d'%(sum(v[0]*v[1] for v in R.values())/n,sum(v[2] for v in R.values()),sum(v[3] for v in R.values()),len(R))


def side(n,v):
    print('==',n,'at',hex(v[6]),'ours | Sega\'s')
    for t,i1,i2,j1,j2 in difflib.SequenceMatcher(None,v[4],v[5],False).get_opcodes():
        for k in range(max(i2-i1,j2-j1)): print('  ' if t=='equal' else '* ',(v[4][i1+k] if i1+k<i2 else '').ljust(30),v[5][j1+k] if j1+k<j2 else '')


def blocks(c,a,z):
    """[(start, instructions, the branch that ends it with its delay slot)], split also where a branch arrives"""
    code=[]; pool=set(); tg=set(); out=[]; cur=[]; start=None; slot=0
    for k in range(a,z,2):
        i=None if k in pool else sh2.decode(c.w[k//2],k)
        if i is None: continue
        if i.kind in('pcl','pcw'): n=4 if i.kind=='pcl' else 2; pool.update(range(i.target,i.target+n,2)); t=i.text.format(str(c.rel[i.target]) if i.target in c.rel else '#'+c.b[i.target:i.target+n].hex())
        else:
            t=i.text if i.target is None else i.text.format('')
            if i.target is not None: tg.add(i.target)
        code.append((k,t,i))
    for k,t,i in code:
        if k in tg and cur: out.append((start,cur,'')); cur=[]
        if slot: slot=0; out[-1]=out[-1][:2]+(out[-1][2]+' / '+t,); continue
        if re.match('(bra|bsr|bt|bf|jmp|jsr|rts|rte)',t): out.append((start if cur else k,cur,t)); cur=[]; slot=i.kind in sh2.DELAYED; continue
        if not cur: start=k
        cur.append(t)
    return out


def order(res,show):
    n=same=0
    for r in res:
        if not r or not r[1]: continue
        o,g,P=r[3]
        for f,a,z,s,e in P:
            A,B=blocks(o,a,z),blocks(g,s,e)
            if len(A)!=len(B):
                k=0
                while k<min(len(A),len(B)) and sorted(A[k][1])==sorted(B[k][1]): k+=1
                A,B=A[:k],B[:k]
            for x,y in zip(A,B):
                if len(x[1])<2 or sorted(x[1])!=sorted(y[1]): continue
                n+=1; same+=x[1]==y[1]
                if show and x[1]!=y[1]: print('==',f,'at',hex(y[0]),'|',x[2],'|',y[2]); [print('  ' if q==w else '* ',q.ljust(30),w) for q,w in zip(x[1],y[1])]
    print(n,'blocks with the same instructions,',same,'in the same order')


if __name__=='__main__':
    import signal; signal.signal(signal.SIGPIPE,signal.SIG_DFL)
    a=sys.argv[1:]
    if a and a[0] in('-h','--help','/?'): sys.exit(__doc__)
    tries=[]
    if 'try' in a: tries=a[a.index('try')+1:]; a=a[:a.index('try')]
    o='order+' in a and 2 or 'order' in a and 1 or 0; a=[x for x in a if x not in('order','order+')]
    env=dict(FIT)
    if 'NONE=1' in a: env={r:'0' for r in RULES}; a.remove('NONE=1')
    env.update(x.split('=',1) for x in a if '=' in x); extra=['-'+x[1:] for x in a if x[0]=='+']
    files=[x[1:].upper() for x in a if x[0]=='@' and len(x)>1]; want=[x for x in a if x[0] not in '+@' and '=' not in x]
    with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        J=jobs(env,extra,files); res=list(ex.map(one,J)); R,s=total(res)
        for r in res:
            if not r[1]: print('does not compile:',r[0][1],compile_(r[0][0],r[0][1],env,r[0][4],{})[:200].replace('\n',' '))
        if o: order(res,o==2)
        for n,v in R.items():
            if n.split(':')[1] in want or n in want: side(n,v)
        if '@' in a:
            for n,v in sorted(R.items(),key=lambda q:-q[1][0]): print('%.2f %4d %s %s'%(v[0],v[1],'bytes' if v[3] else 'code ' if v[2] else '     ',n))
        print(s)
        for t in tries:
            q,s=total(list(ex.map(one,[(f,n,m,dict(env,**dict(x.split('=',1) for x in t.split(','))),o) for f,n,m,e,o in J])))
            up=[n for n in q if q[n][2] and not (n in R and R[n][2])]; dn=[n for n in R if R[n][2] and not (n in q and q[n][2])]
            print(t.ljust(26),s,'| +%d -%d'%(len(up),len(dn)),' '.join(dn[:4]),flush=True)
