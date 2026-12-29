"""Compiles a C file as an old SHC would and prints the assembly.

  python tools/shc.py FILE.c [+OPTION...] [NAME=VALUE...] [profile=NAME]      +speed, +nospeed, +size, +inline=12; -nospeed without one

SHC_DIR: the compiler that shcbuild.py makes. SHC_RUN: what runs a Windows program here, such as wibo. Profiles: see profiles.py.
"""
import glob,os,re,sys
import shcfit as F
import match


def listing(path,env,opts):
    match.prepare('shc',[path]+glob.glob(os.path.dirname(os.path.abspath(path))+'/*.h'))
    s=F.compile_('shc',os.path.splitext(os.path.basename(path))[0].lower(),env,['-cpu=sh2','-optimize=1']+opts,{})
    if s.startswith('FAIL'): sys.exit(s[5:])
    out=[re.sub(r'\s*;.*','',l) for l in s.split('\n')]
    return '\n'.join(l for l in out if l.strip() and l.strip()[0]!='.')+'\n'


if __name__=='__main__':
    env,opts,a=match.settings(sys.argv[1:],'panzer')
    if len(a)!=1: sys.exit(__doc__)
    sys.stdout.write(listing(a[0],env,opts or ['-nospeed']))
