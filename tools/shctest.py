"""Is an SHC the one a game was built with? Compiles Sega's library SBL with it, and looks for each routine in the game's program.

  python tools/shctest.py PROGRAM "OPTIONS" [PART]        such as 1ST_READ.PRG "-cpu=sh2 -optimize=1 -speed -define=_SH" GFS

SBL_DIR: SBL's SEGALIB folder (Hitachi edition, June 1995 developer disc). SHC_DIR: the folder with SHC.EXE. STD_DIR: a folder with
the C library's headers. SHC_RUN: what runs a Windows program here, such as wibo. See README.md.
"""
import sys,os,re,subprocess,glob,struct,shutil,hashlib
from concurrent.futures import ThreadPoolExecutor
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB=os.environ.get('SBL_DIR','sbl/SEGALIB'); SHC=os.path.abspath(os.environ.get('SHC_DIR','compiler')); STD=os.environ.get('STD_DIR',os.path.join(os.path.dirname(os.path.abspath(__file__)),'stdinc'))
RUN=os.environ.get('SHC_RUN','').split()
def togas(t):
    out=[]; lastd='.byte'
    for l in t.split('\n'):
        l=l.split(';')[0].rstrip()
        if not l.strip(): continue
        s=l.strip()
        if s[0]=='+':
            out.append(lastd+' '+re.sub(r"H'([0-9A-F]+)",r'0x\1',s[1:].strip().rstrip(','))); continue
        l=l.rstrip(',')
        m=re.match(r'^(\w+):\s*(.*)$',l)
        if m:
            out.append(m[1]+':'); s=m[2].strip()
            if not s: continue
        op,_,a=s.partition(' '); a=a.strip()
        if op in('.IMPORT','.END'): continue
        if op=='.EXPORT': continue
        if op=='.SECTION':
            n=a.split(',')[0]; out.append('.section .%s,"ax"'%n if n in('P','SEGA_P') else '.section .%s,"aw"'%n); continue
        if op=='.RES.W': out.append('.balign 1\n.space %d'%(2*int(a)));continue
        if op=='.RES.B': out.append('.space %d'%int(a));continue
        if op=='.RES.L': out.append('.space %d'%(4*int(a)));continue
        if op.startswith('.DATA'):
            k={'B':'.byte','W':'.short','L':'.long'}[op[-1]]
            lastd=k; a=re.sub(r"H'([0-9A-F]+)",r'0x\1',a); out.append(k+' '+a);continue
        if op.startswith('.SDATA') or op=='.ALIGN' or op[0]=='.': out.append('.balign 4' if op=='.ALIGN' else '.byte 0');continue
        a=re.sub(r"H'([0-9A-F]+)",r'0x\1',a)
        a=re.sub(r'\b(R\d+|PR|MACL|MACH|GBR|SR|VBR)\b',lambda m:m[1].lower(),a)
        out.append('\t'+op.lower()+' '+a)
    return '\n'.join(out)+'\n'
def compile1(path,opts,inc,work):
    b=os.path.splitext(os.path.basename(path))[0].lower(); d=work+'/'+b+hashlib.md5(path.encode()).hexdigest()[:4]; os.makedirs(d,exist_ok=True)
    for g in inc+[os.path.dirname(path)]:
        for h in glob.glob(g+'/*.[Hh]'):
            shutil.copy(h,d+'/'+os.path.basename(h).lower())
    shutil.copy(path,d+'/x.c')
    s=open(d+'/x.c','rb').read().replace(b'\x1a',b''); s=re.sub(rb'#\s*include\s*["<]([^">]+)[">]',lambda m:b'#include "'+m[1].lower().split(b'\\')[-1].split(b'/')[-1]+b'"',s); open(d+'/x.c','wb').write(s)
    for h in glob.glob(d+'/*.h'):
        q=open(h,'rb').read().replace(b'\x1a',b''); open(h,'wb').write(re.sub(rb'#\s*include\s*["<]([^">]+)[">]',lambda m:b'#include "'+m[1].lower()+b'"',q))
    env=dict(os.environ,SHC_LIB=SHC,SHC_TMP=d,TMP=d)
    r=subprocess.run(RUN+[SHC+'/shc.exe']+opts+['-code=asmcode','x.c'],cwd=d,env=env,capture_output=True,timeout=20)
    if not os.path.exists(d+'/x.src'): return b,None,(r.stdout+r.stderr)[-300:]
    open(d+'/x.s','w').write(togas(open(d+'/x.src',encoding='latin1').read()))
    r=subprocess.run(['sh-elf-as','-big','--isa=sh2','-o',d+'/x.o',d+'/x.s'],capture_output=True,text=True)
    if r.returncode: return b,None,r.stderr[:300]
    sec='.P'
    subprocess.run(['sh-elf-objcopy','-O','binary','-j',sec,d+'/x.o',d+'/x.b'])
    code=open(d+'/x.b','rb').read()
    rel={}
    for l in subprocess.run(['sh-elf-objdump','-r','-j',sec,d+'/x.o'],capture_output=True,text=True).stdout.splitlines():
        p=l.split()
        if len(p)==3 and p[1].startswith('R_SH'): rel[int(p[0],16)]=(p[1],p[2])
    sy=[]
    for l in subprocess.run(['sh-elf-nm','-n',d+'/x.o'],capture_output=True,text=True).stdout.splitlines():
        p=l.split()
        if len(p)==3 and p[1] in 'tT' and p[2][0]=='_': sy.append((int(p[0],16),p[2]))
    return b,(code,rel,sy),''
if __name__=='__main__':
    if len(sys.argv)<3: sys.exit(__doc__)
    opts=sys.argv[2].split(); pat=sys.argv[3] if len(sys.argv)>3 else '*'
    work=os.path.join(ROOT,'build','shctest')
    files=sorted(glob.glob(f'{LIB}/{pat}/*.C'))
    with ThreadPoolExecutor(4) as p: res=list(p.map(lambda f:compile1(f,opts,([STD] if STD else [])+[LIB+'/INCLUDE'],work),files))
    G=open(sys.argv[1],'rb').read()
    tot=hit=0; tb=hb=0; miss=[]
    for b,c,e in res:
        if not c: print('FAIL',b,e); continue
        code,rel,sy=c
        for i,(a,n) in enumerate(sy):
            z=sy[i+1][0] if i+1<len(sy) else len(code)
            # code of routine up to last instruction; mask: pc-relative loads whole word low byte? keep; relocated longs any
            rx=b''; k=a
            while k<z:
                if k in rel and rel[k][0]=='R_SH_DIR32': rx+=b'....'; k+=4
                elif k in rel: rx+=re.escape(code[k:k+1])[:0]+b'..'; k+=2
                else: rx+=re.escape(code[k:k+2]); k+=2
            if z-a<8: continue
            tot+=1; tb+=z-a
            m=re.search(rx,G,re.S)
            if m: hit+=1; hb+=z-a; print('HIT',b,n,hex(0x06004000+m.start()),z-a)
            else: miss.append(b+n)
    print(opts,f'{hit}/{tot} routines {hb}/{tb} bytes')
