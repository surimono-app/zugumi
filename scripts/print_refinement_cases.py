"""Print the RC17 measured manuscripts at physical size, retaining diagnosis pages."""
import argparse
from pathlib import Path
from browser_env import ROOT
from make_refinement_reader import manuscripts
from print_readability_cases import build

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--record',type=Path,default=ROOT/'evidence/rc17/cases/current-chromium.json')
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc17')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    a=p.parse_args()
    build(a.record,a.output,a.dist,manifest=manuscripts(),title='改行・循環・多人数の実寸見本')
