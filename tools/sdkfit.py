"""sdkfit.py [panzer|fit|none] [NAME=VALUE..] [@FILE] [-l] [-v ROUTINE]
Sega's finished sample programs of December 1994 (built with -speed) against what the adapted compiler makes of their source. A second reference
beside shcfit.py's library. Both are on Sega's developer disc of June 1995: SEGA_SDK=folder of its SATURN/SBL/HITACHI. Nothing of it is in this repository.
-l lists every file, -v shows one routine, @FILE takes only the files with this in their name"""
import sys,os,glob,re,hashlib; import shcfit as F,sysrof,profiles
from concurrent.futures import ProcessPoolExecutor
H=os.environ.get('SEGA_SDK') or sys.exit(__doc__); G=H+'/SEGAGAME'; M=H+'/SEGASMP'
a=sys.argv[1:]; v=a[a.index('-v')+1] if '-v' in a else ''; want=[x[1:].upper() for x in a if x[0]=='@']
prof=next((x for x in a if x in('panzer','fit','none')),'panzer')
env=dict(profiles.PROFILES['panzer'] if prof=='panzer' else profiles.FIT if prof=='fit' else {r:'0' for r in profiles.RULES}); env.update(x.split('=',1) for x in a if '=' in x)
J=[(G+'/SMP.ABS',p,'game',[]) for p in sorted(glob.glob(G+'/*.C')+glob.glob(G+'/*/*.C'))]
for p in sorted(glob.glob(M+'/*/*.C')+glob.glob(M+'/*/*/*.C')):
    n=os.path.basename(p)[:-2].upper(); q=M+'/ABS/'+{'SMPGFS01':'SMPGFS1A','SMPSPR20':'SMPSPR2','SMPSPR70':'SMPSPR7','SMPDBG10':'SMPDBG1','SMPINT1':'SMPINT0','SCLDATA':'SMPSCL3','TEXTUR':'SMPSCL5','V_BLANK':'SMPSCL1','SET_VB':'SMPSCL1'}.get(n,n)+'.ABS'
    if os.path.exists(q): J.append((q,p,os.path.basename(os.path.dirname(p)).lower(),['-define=_SH']))


def prep(d,fs):
    os.makedirs(d,exist_ok=True)
    for f in fs:
        b=re.sub(rb'#\s*include\s*["<]([^">]+)[">]',lambda m:b'#include "'+m[1].lower().split(b'\\')[-1].split(b'/')[-1]+b'"',open(f,'rb').read().replace(b'\x1a',b'')); p=d+'/'+os.path.basename(f).lower()
        if not os.path.exists(p) or open(p,'rb').read()!=b: open(p,'wb').write(b)
def norm(l): return [re.sub(r'^(mov\.[lw]|mova) [^@,]*,(r\d+)$',r'\1 =,\2',x) if re.match(r'mov(\.[lw]|a) [^@r]',x) else re.sub(r'^bsr .*','bsr',x) for x in l]
IMG={}
def image(q):
    """the files in a program: name, tool and date, bytes, {address: name}"""
    if q not in IMG:
        IMG[q]=[(m.name.lower(),m.tool,bytes(b),{x:y[1:] for s_,x,y in m.exports if s_==i}) for m in sysrof.load(q) for i,(k,b) in enumerate(m.sections) if k=='P' and any(b)]
    return IMG[q]
def bare(src):
    """only the code: of other sections the labels"""
    out=[]; code=True
    for l in src.split('\n'):
        m=re.match(r'\s+\.SECTION\s+(\w+)',l)
        if m: code=m[1]=='P'; out.append(l); continue
        if code or re.match(r'\s+\.(IMPORT|EXPORT|END)',l): out.append(l); continue
        m=re.match(r'(\w+):',l); m and out.append(m[1]+':'); 
        if re.search(r'\.(S?DATA|RES)',l) and out[-1].endswith(':'): out.append('          .RES.B 1')
    return '\n'.join(out)


def one(j):
    q,p,fo,opts=j; n=os.path.basename(p)[:-2].lower(); d='ref_'+fo
    src=F.compile_(d,n,env,['-cpu=sh2','-optimize=1','-speed']+opts,{})
    if src.startswith('FAIL'): return n,src[:300].replace('\n',' ')
    o=F.ours(bare(src),{})
    if o is None: return n,'does not assemble'
    have=set(o.names.values())
    if not have: return n,None
    M_=[m for m in image(q) if m[0]==n] or [m for m in image(q) if have&set(m[3].values()) and m[1].startswith('C_')]
    if not M_: return n,'not in '+os.path.basename(q)
    _,tool,L,N=M_[0]
    # a static routine isn't among the names: it stands where ours puts it, between the same neighbours
    g=F.Code(L,{},dict(N)); at={}; W0=['-cpu=sh2','-optimize=1','-speed']+opts
    for turn in range(4):
        P=F.pair(o,g); new={f:at[f]^2 if f in at and (x-s_)%4 else at.get(f,32+s_%4) for f,x,z,s_,e in P}
        if new==at: break
        o2=F.ours(bare(F.compile_(d,n,env,W0,new)),new)
        if not o2: break
        o=o2; at=new
    def look(o):
        R={}
        for f,x,z,s,e in F.pair(o,g):
            A,_=o.routine(x,z); B,_=g.routine(s,e); A2,B2=norm(A),norm(B); R[f]=(f,F.like(A2,B2),len(B2),A2==B2 and A.jumps==B.jumps,A2,B2)
        return R
    R=look(o)
    if not all(r[3] for r in R.values()):       # behind constants the compiler can be two bytes off about where a routine starts
        e2=dict(env,ASM_OLD_ISSUE=str(int(env.get('ASM_OLD_ISSUE','0'))^1024)); o2=F.ours(bare(F.compile_(d,n,e2,W0,at)),at)
        for f,r in (look(o2) if o2 else {}).items():
            if f in R and not R[f][3] and r[1]>R[f][1]: R[f]=r
    out=list(R.values())
    return n,out
if __name__=='__main__':
    INC=glob.glob(F.T.STD+'/*.h')+glob.glob(H+'/SEGALIB/INCLUDE/*.H')
    for d in {j[2] for j in J}: prep(F.W+'/src/ref_'+d,INC+[f for j in J if j[2]==d for f in [x for x in glob.glob(os.path.dirname(j[1])+'/*') if os.path.isfile(x) and not x.upper().endswith(('.ABS','.OBJ','.EXE'))]+(glob.glob(M+'/V_BLANK/*.H')+glob.glob(M+'/SPR/*/*.H') if d!='game' else glob.glob(G+'/*.[H]')+glob.glob(G+'/*/*.[H]'))]+[f for j in J if j[2]==d and d!='game' for f in glob.glob(os.path.dirname(j[1])+'/*/*.[CH]')+(glob.glob(M+'/SCL/GRAPHIC/*') if 'SCL' in j[1] else [])])
    J=[j for j in J if not want or any(w in os.path.basename(j[1]).upper() for w in want)]; N=w=c=t=0
    with ProcessPoolExecutor(4) as e: R=list(e.map(one,J))
    for n,r in R:
        if not r: continue
        if isinstance(r,str):
            if '-l' in a: print(n,r)
            continue
        if '-l' in a: print(n,'%.2f'%(sum(x[1]*x[2] for x in r)/max(1,sum(x[2] for x in r))),' '.join('%s=%s'%(x[0],'same' if x[3] else '%.2f'%x[1]) for x in r))
        for f,l,k,q,A,B in r:
            N+=k; w+=l*k; c+=q; t+=1
            if f==v: F.side(f,(0,0,0,0,A,B,0))
    print('likeness %.4f, same code %d of %d, %d instructions'%(w/max(N,1),c,t,N))
