"""Hitachi's object and library files (SYSROF), as SHC and LBR wrote them: for each module its sections, symbols and relocations.

  python tools/sysrof.py FILE        lists what is in it
"""
import sys
from collections import namedtuple
Module=namedtuple('Module','name tool sections imports exports relocs')       # sections: name, bytes. exports: section, address, name
Reloc=namedtuple('Reloc','section address external index')                    # external: index into imports, else a section's index


def records(b):
    for o in range(0,len(b),256):               # a library starts each module on a page of 256 bytes
        if b[o]&0x7f==0 and b[o+1:o+4]==b'\x21\0\x80':
            r=[]; p=o
            while p<len(b) and b[p+1]>=3:
                t,l=b[p]&0x7f,b[p+1]
                if sum(b[p:p+l])&255!=255: raise ValueError('checksum at %x'%p)
                r.append((t,b[p+2:p+l-1])); p+=l
                if t==0x7f: break
            yield r


def load(path):
    out=[]
    for r in records(open(path,'rb').read()):
        name=tool=''; S=[]; I=[]; E=[]; L=[]; B=[]; cur=u=0; units={}
        for t,d in r:
            if t==6:                        # a linked program has one of these for each file in it
                if S: out.append(Module(name,tool,S,I,E,L))
                if name: u+=1; units[u-1]=S,B,L
                S=[]; I=[]; E=[]; L=[]; B=[]
                n=d[7]; name=d[8:8+n].decode('latin1'); k=8+n; tool=d[k+1:k+1+d[k]].decode('latin1')+' '+d[k+1+d[k]:].decode('latin1')
            elif t==8: k=16 if d[14]==255 else 14; n=d[k]; S.append((d[k+1:k+1+n].decode('latin1'),bytearray(int.from_bytes(d[5:9],'big')))); B.append(int.from_bytes(d[1:5],'big'))     # a linked program's has an address
            elif t==0xc:
                p=0
                while p<len(d): n=d[p+1]; I.append(d[p+2:p+2+n].decode('latin1')); p+=2+n
            elif t==0x14:
                p=0
                while p<len(d): n=d[p+7]; E.append((d[p]<<8|d[p+1],int.from_bytes(d[p+3:p+7],'big'),d[p+8:p+8+n].decode('latin1'))); p+=8+n
            elif t==0x1a:
                cur=d[2]<<8|d[3]; units[u]=S,B,L; S_,B_,L_=units[d[0]<<8|d[1]]
            elif t==0x1c: a=int.from_bytes(d[1:5],'big')-B_[cur]; n=d[5]; S_[cur][1][a:a+n]=d[6:6+n]
            elif t==0x20:
                p=0
                while p<len(d):
                    a=int.from_bytes(d[p+1:p+5],'big')
                    if d[p+7]==4: L_.append(Reloc(cur,a,d[p+8]==2,d[p+9]<<8|d[p+10])); p+=12
                    elif d[p+7]==0xb and d[p+12]==4: S_[cur][1][a:a+4]=d[p+13:p+17]; L_.append(Reloc(cur,a,False,d[p+8]<<8|d[p+9])); p+=19     # ASMSH
                    else: raise ValueError('relocation '+d[p:p+24].hex(' '))
        out.append(Module(name,tool,S,I,E,L))
    return out


if __name__=='__main__':
    if len(sys.argv)!=2: sys.exit(__doc__)
    for m in load(sys.argv[1]):
        print(m.name,m.tool,[(n,len(b)) for n,b in m.sections])
        for s,a,n in m.exports: print('  %d:%04x %s'%(s,a,n))
        print('  uses',' '.join(m.imports)); print('  ',len(m.relocs),'relocations',sorted({(r.section,r.external) for r in m.relocs}))
