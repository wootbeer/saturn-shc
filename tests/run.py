"""Does the compiler that was built follow the rules? Compiles tests/rules.c and compares it with tests/rules.txt.

  python tests/run.py            write: takes what it makes now as right. Look at the difference first
"""
import difflib,os,sys
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H+'/../tools')
import shc                                          # noqa: E402
from profiles import PROFILES                       # noqa: E402
new=shc.listing(H+'/rules.c',PROFILES['panzer'],['-speed'])
if 'write' in sys.argv: open(H+'/rules.txt','w').write(new); print('written'); sys.exit()
old=open(H+'/rules.txt').read()
if new==old: print('as it should be'); sys.exit()
sys.stdout.writelines(difflib.unified_diff(old.splitlines(1),new.splitlines(1),'rules.txt','now')); sys.exit(1)
