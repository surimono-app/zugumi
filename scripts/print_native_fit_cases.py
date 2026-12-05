"""Print the RC18 measured manuscripts at physical size, retaining diagnosis pages."""
import argparse
from pathlib import Path
from browser_env import ROOT
from make_native_fit_reader import manuscripts
from print_readability_cases import build

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--record',type=Path,default=ROOT/'evidence/rc18/cases/current-chromium.json')
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc18')
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    a=p.parse_args()
    build(a.record,a.output,a.dist,manifest=manuscripts(),title='小さな紙面の設計図の実寸見本')
